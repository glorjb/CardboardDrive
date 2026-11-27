from __future__ import annotations

from dataclasses import dataclass, field
import logging
import math
import threading
import time

import cv2
import numpy as np

from .controllers import OutputPump
from .gestures import GestureWorker, PedalState
from .pedals import TiltPedals
from .markers import board_points, marker_image
from .settings import Profile, data_dir
from .steering import SteeringEngine, SteeringState
from .vision import CameraModel, Pose, WheelTracker

log = logging.getLogger(__name__)


def render_board(config, angle: float, width=960, height=600, tilt=0.30, occluded=()) -> np.ndarray:
    """A synthetic camera frame, fed through exactly the same ArUco detector."""
    model = CameraModel.approximate(width, height)
    rz = cv2.Rodrigues(np.array([0, 0, math.radians(angle)], np.float64))[0]
    swing = cv2.Rodrigues(np.array([tilt, -0.18, 0], np.float64))[0]
    rv = cv2.Rodrigues(swing @ rz)[0]
    tv = np.array([0, 0, config.diameter_mm * 2.0], np.float64)
    frame = np.full((height, width, 3), (31, 33, 35), np.uint8)
    ring = np.array([[math.cos(a) * config.diameter_mm / 2, math.sin(a) * config.diameter_mm / 2, 0]
                     for a in np.linspace(0, 2 * math.pi, 120)], np.float64)
    polygon = cv2.projectPoints(ring, rv, tv, model.matrix, model.distortion)[0].astype(np.int32)
    cv2.fillPoly(frame, [polygon], (163, 186, 207), cv2.LINE_AA)
    for marker_id, points in board_points(config).items():
        if marker_id in occluded:
            continue
        center = points.mean(axis=0)
        expanded = center + (points - center) * (config.marker_mm + 8) / config.marker_mm
        target = cv2.projectPoints(expanded, rv, tv, model.matrix, model.distortion)[0].reshape(4, 2).astype(np.float32)
        image = marker_image(marker_id, 300, round(300 * 4 / config.marker_mm))
        size = image.shape[0] - 1
        source = np.array([[0, 0], [size, 0], [size, size], [0, size]], np.float32)
        transform = cv2.getPerspectiveTransform(source, target)
        warped = cv2.warpPerspective(image, transform, (width, height), flags=cv2.INTER_NEAREST, borderValue=255)
        mask = np.zeros((height, width), np.uint8)
        cv2.fillConvexPoly(mask, np.round(target).astype(np.int32), 255)
        frame[mask > 0] = cv2.cvtColor(warped, cv2.COLOR_GRAY2BGR)[mask > 0]
    return frame


@dataclass
class Snapshot:
    frame: np.ndarray | None
    pose: Pose
    steering: SteeringState
    fps: float
    message: str
    camera_name: str
    stamp: float
    pedals: PedalState = field(default_factory=PedalState)


class Runtime:
    def __init__(self, profile: Profile, pump: OutputPump):
        self.profile = profile
        self.pump = pump
        self.engine = SteeringEngine(profile.tuning)
        self.tilt_pedals = TiltPedals()
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.source: str | int | None = None
        self.demo_angle = 0.0
        self.demo_sweep = False
        self.demo_occluded: tuple[int, ...] = ()
        self.camera_model: CameraModel | None = None
        self.tracker = WheelTracker(profile.board)
        self.latest = Snapshot(None, Pose(None, 0, ()), self.engine.state, 0, "Select a camera or start the optical demo", "OFFLINE", 0)

    def apply_profile(self, profile: Profile):
        profile.validate()
        self.pump.set_armed(False)
        with self.lock:
            self.profile = profile
            self.engine = SteeringEngine(profile.tuning)
            self.tilt_pedals = TiltPedals()
            self.tracker = WheelTracker(profile.board, self.camera_model)
            self.pump.timeout = profile.tuning.loss_timeout_ms / 1000

    def snapshot(self) -> Snapshot:
        with self.lock:
            return self.latest

    def center(self):
        with self.lock:
            self.engine.center(time.monotonic())
            self.tilt_pedals = TiltPedals()
            if len(self.latest.pose.marker_ids) >= 2 and self.latest.pose.pitch_deg is not None:
                self.tilt_pedals.center(self.latest.pose.pitch_deg)
            self.latest.steering = self.engine.state
            self.pump.publish(0)

    def resume_turn(self):
        with self.lock:
            self.engine.resume(time.monotonic())
            self.latest.steering = self.engine.state
            self.pump.publish(0)

    def clear_center(self):
        self.pump.set_armed(False)
        with self.lock:
            self.engine.invalidate()
            self.tilt_pedals = TiltPedals()
            self.latest.steering = self.engine.state

    def _camera_path(self):
        return data_dir() / f"camera-{self.latest.camera_name.replace(' ', '-').replace('/', '-')}.json"

    def set_camera_model(self, model: CameraModel):
        with self.lock:
            self.camera_model = model
            self.tracker.camera = model
            self.engine.invalidate()
            self.tilt_pedals = TiltPedals()
            self.pump.set_armed(False)
            model.save(self._camera_path())

    def start(self, source: str | int):
        self.stop()
        self.source = source
        self.stop_event.clear()
        with self.lock:
            self.engine.invalidate()
            self.tilt_pedals = TiltPedals()
            self.camera_model = None
            self.tracker = WheelTracker(self.profile.board)
            self.latest = Snapshot(None, Pose(None, 0, ()), self.engine.state, 0, "Opening source...", str(source), time.monotonic())
        self.thread = threading.Thread(target=self._run, name="camera-and-pose", daemon=True)
        self.thread.start()

    def stop(self):
        self.pump.set_armed(False)
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                # Do not start a second reader while a Windows camera backend is stuck.
                raise RuntimeError("Camera backend is still closing. Wait a moment and try again.")
        self.thread = None
        self.source = None
        with self.lock:
            self.engine.invalidate()
            self.tilt_pedals = TiltPedals()
            self.latest = Snapshot(None, Pose(None, 0, ()), self.engine.state, 0, "Camera stopped", "OFFLINE", time.monotonic())

    def _open_camera(self):
        indices = range(5) if self.source == "auto" else [int(self.source)]
        for index in indices:
            for backend, name in [(cv2.CAP_DSHOW, "DirectShow"), (cv2.CAP_MSMF, "MSMF")]:
                if self.stop_event.is_set():
                    return None
                cap = cv2.VideoCapture(index, backend)
                preferred_size = (1280, 720)
                camera_name = f"Camera {index} / {name}"
                saved_lens = data_dir() / f"camera-{camera_name.replace(' ', '-').replace('/', '-')}.json"
                if saved_lens.exists():
                    preferred_size = CameraModel.load(saved_lens).size
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, preferred_size[0])
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, preferred_size[1])
                cap.set(cv2.CAP_PROP_FPS, 30)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                if cap.isOpened():
                    ok, frame = cap.read()
                    if ok and frame is not None:
                        self.latest.camera_name = f"Camera {index} / {name}"
                        return cap
                cap.release()
        return None

    def _run(self):
        cap = None
        gestures = GestureWorker()
        gestures_active = False
        gesture_config = None
        try:
            if self.source != "demo":
                cap = self._open_camera()
                if cap is None:
                    raise RuntimeError("No readable webcam. Check the privacy shutter, camera permissions, and other apps. Select an index manually if needed.")
                path = self._camera_path()
                if path.exists():
                    self.camera_model = CameraModel.load(path)
                    self.tracker.camera = self.camera_model
            else:
                self.latest.camera_name = "OPTICAL DEMO / synthetic frames"
            last = time.monotonic()
            fps = 0.0
            started = last
            demo_current = self.demo_angle
            demo_key = None
            demo_frame = None
            while not self.stop_event.is_set():
                if cap:
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        raise RuntimeError("Webcam disconnected or returned an empty frame. Output disarmed. Reconnect the source.")
                else:
                    now = time.monotonic()
                    target = math.sin((now - started) * 0.65) * 220 if self.demo_sweep else self.demo_angle
                    step = 360 * max(1 / 60, now - last)
                    demo_current += max(-step, min(step, target - demo_current))
                    key = (demo_current, self.demo_occluded, id(self.profile.board))
                    if key != demo_key:
                        demo_frame = render_board(self.profile.board, demo_current, occluded=self.demo_occluded)
                        demo_key = key
                    frame = demo_frame
                stamp = time.monotonic()
                with self.lock:
                    self.tracker.min_confidence = self.profile.tuning.min_confidence
                    pose = self.tracker.process(frame)
                    state = self.engine.update(pose.angle, pose.confidence, stamp)
                    tuning = self.profile.tuning
                    pedals_enabled = tuning.palm_pedals and cap is not None
                    use_gestures = pedals_enabled and tuning.pedal_mode == "palms"
                    if use_gestures:
                        tuning = self.profile.tuning
                        config = (tuning.swap_pedals, tuning.gas_limit, tuning.brake_limit)
                        if config != gesture_config or not gestures_active:
                            gestures.reset()
                            gesture_config = config
                        gestures.submit(frame, stamp, self.profile.tuning)
                        pedals = gestures.snapshot(stamp)
                    else:
                        if gestures_active:
                            gestures.reset()
                        pedals = PedalState()
                    gestures_active = use_gestures
                    # Even fresh hands cannot drive through lost/uncalibrated steering.
                    if use_gestures and (not state.tracking or state.needs_center or state.needs_recovery):
                        pedals = PedalState(status="Pedals released - steering not ready", hands=pedals.hands, stamp=pedals.stamp)
                        gestures.reset()
                    if pedals_enabled and tuning.pedal_mode == "tilt":
                        pedals = self.tilt_pedals.update(pose, state.tracking and not state.needs_center and not state.needs_recovery,
                                                         stamp, tuning)
                    else:
                        self.tilt_pedals.release()
                    self.pump.publish(state.output, pedals.gas, pedals.brake, pedals.stamp)
                    interval = max(0.0001, stamp - last)
                    fps = fps * 0.85 + (1 / interval) * 0.15 if fps else 1 / interval
                    self.latest = Snapshot(frame, pose, state, fps, pose.message, self.latest.camera_name, stamp, pedals)
                last = stamp
                if not cap:
                    self.stop_event.wait(max(0.001, 1 / 30 - (time.monotonic() - stamp)))
        except Exception as exc:
            log.exception("Tracking stopped")
            self.pump.set_armed(False)
            with self.lock:
                self.engine.invalidate()
                self.latest = Snapshot(None, Pose(None, 0, ()), self.engine.state, 0, str(exc), self.latest.camera_name, time.monotonic())
        finally:
            gestures.close()
            if cap:
                cap.release()

