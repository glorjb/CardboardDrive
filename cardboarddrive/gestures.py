"""Local palm pedals. Hand inference never blocks the steering camera loop."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import threading
import time

import cv2
import numpy as np


@dataclass(frozen=True)
class Hand:
    side: str
    opened: bool
    points: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class PedalState:
    gas: float = 0.0
    brake: float = 0.0
    status: str = "Camera pedals off"
    hands: tuple[Hand, ...] = ()
    stamp: float = 0.0


def open_palm(points) -> bool:
    """Four extended fingers; thumb may stay behind the wheel to support it.

    Pixel-space joint geometry makes this independent of wheel/hand rotation.
    Require straight PIP joints and tips farther from the wrist than PIP joints.
    """
    p = np.asarray(points, dtype=float)
    if p.shape != (21, 2) or not np.isfinite(p).all():
        return False
    if np.linalg.norm(p[0] - p[9]) < 12:
        return False
    extended = 0
    for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
        a, b = p[mcp] - p[pip], p[tip] - p[pip]
        cosine = np.dot(a, b) / max(1e-6, np.linalg.norm(a) * np.linalg.norm(b))
        if cosine < -0.75 and np.linalg.norm(p[tip] - p[0]) > 1.18 * np.linalg.norm(p[pip] - p[0]):
            extended += 1
    return extended == 4


class HandDetector:
    def __init__(self):
        import mediapipe as mp
        self.mp = mp
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(Path(__file__).parent / "assets/hand_landmarker.task")),
            running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2,
            min_hand_detection_confidence=0.35, min_hand_presence_confidence=0.35,
            min_tracking_confidence=0.6)
        self.detector = mp.tasks.vision.HandLandmarker.create_from_options(options)
        self.last_ms = -1

    def detect(self, frame, stamp) -> tuple[Hand, ...]:
        height, width = frame.shape[:2]
        scale = min(1.0, 640 / width)
        small = cv2.resize(frame, (round(width * scale), round(height * scale))) if scale < 1 else frame
        # Use selfie pixels internally; return coordinates in the raw camera frame.
        rgb = cv2.cvtColor(cv2.flip(small, 1), cv2.COLOR_BGR2RGB)
        self.last_ms = max(self.last_ms + 1, round(stamp * 1000))
        result = self.detector.detect_for_video(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb), self.last_ms)
        hands = []
        for landmarks in result.hand_landmarks:
            points = tuple(((1 - p.x) * width, p.y * height) for p in landmarks)
            if any(x < 0 or x >= width or y < 0 or y >= height for x, y in points):
                continue
            # Hidden thumbs on a cardboard rim make model handedness unreliable.
            # Explicit camera-side zones are stable, independent of preview mirroring.
            wrist_x = points[0][0] / width
            if 0.44 < wrist_x < 0.56:
                continue
            side = "Right" if wrist_x <= 0.44 else "Left"
            hands.append(Hand(side, open_palm(points), points))
        # Two hands in the same zone are ambiguous; release both.
        if len({h.side for h in hands}) != len(hands):
            return ()
        return tuple(hands)

    def close(self):
        self.detector.close()


class PedalFilter:
    def __init__(self):
        self.since = {"Right": None, "Left": None}
        self.last_stamp = None

    def update(self, hands, stamp, tuning):
        if self.last_stamp is not None and stamp - self.last_stamp > 0.2:
            self.since = {"Right": None, "Left": None}
        self.last_stamp = stamp
        values = {}
        for side in self.since:
            opened = any(h.side == side and h.opened for h in hands)
            if not opened:
                self.since[side] = None
            elif self.since[side] is None:
                self.since[side] = stamp
            # 120 ms confirmation, then 250 ms rise. Release is immediate.
            values[side] = min(1.0, max(0.0, (stamp - self.since[side] - 0.12) / 0.25)) if opened else 0.0
        gas_side, brake_side = ("Left", "Right") if tuning.swap_pedals else ("Right", "Left")
        gas, brake = values[gas_side] * tuning.gas_limit, values[brake_side] * tuning.brake_limit
        return PedalState(gas, brake, "Palms detected" if hands else "No hands - pedals released", tuple(hands), stamp)


class GestureWorker:
    """Single replaceable frame slot; stale/disabled results cannot press a pedal."""
    def __init__(self, detector_factory=HandDetector):
        self.factory = detector_factory
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stop_event = threading.Event()
        self.pending = None
        self.generation = 0
        self.result = PedalState()
        self.thread = threading.Thread(target=self._run, name="palm-pedals", daemon=True)
        self.thread.start()

    def submit(self, frame, stamp, tuning):
        with self.lock:
            self.pending = (frame, stamp, replace(tuning), self.generation)
        self.wake.set()

    def reset(self):
        with self.lock:
            self.generation += 1
            self.pending = None
            self.result = PedalState()

    def snapshot(self, now):
        with self.lock:
            result = self.result
        if now - result.stamp > 0.2:
            return PedalState(status=result.status if result.status.startswith("Hand detection error") else "Waiting for fresh hands - pedals released")
        return result

    def _run(self):
        detector = None
        active_generation = -1
        pedal_filter = PedalFilter()
        try:
            while not self.stop_event.is_set():
                self.wake.wait(0.1)
                self.wake.clear()
                with self.lock:
                    task, self.pending = self.pending, None
                if task is None:
                    continue
                frame, stamp, tuning, generation = task
                if active_generation != generation:
                    pedal_filter = PedalFilter()
                    active_generation = generation
                if detector is None:
                    detector = self.factory()
                result = pedal_filter.update(detector.detect(frame, stamp), stamp, tuning)
                with self.lock:
                    if generation == self.generation:
                        self.result = result
        except Exception as exc:
            with self.lock:
                self.result = PedalState(status=f"Hand detection error: {exc}. Restart camera to retry.")
        finally:
            if detector is not None:
                detector.close()

    def close(self):
        self.stop_event.set()
        self.wake.set()
        self.thread.join(timeout=2)
