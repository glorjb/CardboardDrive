"""Replay the supplied four screenshots through camera, steering, palms and mock output.

Usage: python tools/replay_palm_photos.py <screenshot-directory>
No webcam or Windows controller is opened. Photos are not copied into the project.
"""
from pathlib import Path
import argparse
import json
import os
import sys
import tempfile
import time

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cardboarddrive.controllers import OutputPump, SimulatedController
from cardboarddrive.runtime import Runtime
from cardboarddrive.settings import BoardConfig, Profile, Tuning

parser = argparse.ArgumentParser()
parser.add_argument("directory", type=Path)
args = parser.parse_args()
cases = [("213951", (1, 0)), ("213956", (0, 1)), ("214002", (0, 0)), ("214009", (1, 1))]


class Camera:
    frame = None
    def read(self):
        time.sleep(1 / 30)
        return True, self.frame
    def release(self):
        pass


def photo(name):
    image = cv2.imread(str(args.directory / f"HALO 2026-11-26 {name}.png"))
    assert image is not None and image.shape[:2] == (1600, 2560)
    return cv2.resize(cv2.flip(image[446:1260, 345:1793], 1), (1280, 720))


with tempfile.TemporaryDirectory(prefix="CardboardDrive-palm-replay-") as folder:
    os.environ["LOCALAPPDATA"] = folder
    sink = SimulatedController()
    pump = OutputPump(sink)
    runtime = Runtime(Profile(board=BoardConfig(marker_mm=32, radius_mm=71), tuning=Tuning(palm_pedals=True, pedal_mode="palms")), pump)
    camera = Camera()
    camera.frame = photo("214002")
    runtime._open_camera = lambda: camera
    results = []
    try:
        runtime.start(0)
        deadline = time.monotonic() + 6
        while runtime.snapshot().pose.angle is None and time.monotonic() < deadline:
            time.sleep(.02)
        runtime.center()
        pump.set_armed(True)
        for name, expected in cases:
            camera.frame = photo(name)
            started = time.monotonic()
            matched_since = None
            while time.monotonic() - started < 30:
                time.sleep(.03)
                snap = runtime.snapshot()
                match = (sink.gas, sink.brake) == expected and snap.steering.tracking
                if match:
                    matched_since = matched_since or time.monotonic()
                    if time.monotonic() - matched_since > .25:
                        break
                else:
                    matched_since = None
            assert matched_since is not None and time.monotonic() - matched_since > .25, (name, expected, sink.gas, sink.brake, snap.steering.status, snap.pedals.status)
            result = {"photo": name, "gas": sink.gas, "brake": sink.brake, "markers": list(snap.pose.detected_ids), "fps": round(snap.fps, 1)}
            results.append(result)
            print(json.dumps(result), flush=True)
        camera.frame = np.zeros((720, 1280, 3), np.uint8)
        time.sleep(.5)
        assert sink.gas == sink.brake == sink.value == 0
        print("PASS: four poses through full runtime and simulated X/Y/Z; blank frame releases all controls.", flush=True)
    finally:
        runtime.stop()
        pump.close()
