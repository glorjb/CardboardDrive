import math
import time

import cv2
import numpy as np
import pytest

from cardboarddrive.pedals import TiltPedals
from cardboarddrive.settings import Tuning, BoardConfig
from cardboarddrive.vision import Pose, CameraModel, WheelTracker, pedal_pitch
from cardboarddrive.markers import board_points


def pose(pitch, ids=(0, 1, 2, 3)):
    return Pose(0, 1, ids, pitch_deg=pitch)


@pytest.mark.parametrize("pitch", [-25, -10, 0, 10, 25])
@pytest.mark.parametrize("roll", [-150, -90, 0, 90, 150])
def test_pitch_is_independent_of_steering_and_survives_pose_fit(pitch, roll):
    rx = cv2.Rodrigues(np.array([math.radians(pitch), 0, 0]))[0]
    rz = cv2.Rodrigues(np.array([0, 0, math.radians(roll)]))[0]
    rotation = rx @ rz
    assert pedal_pitch(rotation) == pytest.approx(pitch)
    config = BoardConfig(marker_mm=32, radius_mm=71)
    camera = CameraModel.approximate(1280, 720)
    tracker = WheelTracker(config, camera)
    rv = cv2.Rodrigues(rotation)[0]
    corners = [cv2.projectPoints(points, rv, np.array([0., 0., 500.]), camera.matrix, camera.distortion)[0].reshape(4, 2) for points in board_points(config).values()]
    fitted = tracker.estimate(corners, np.array([[0], [1], [2], [3]]), camera)
    assert fitted.pitch_deg == pytest.approx(pitch, abs=.1)


def test_tilt_needs_center_and_two_markers_then_neutral_releases():
    pedals = TiltPedals()
    tuning = Tuning()
    assert pedals.update(pose(20), True, 0, tuning).gas == 0
    pedals.center(10)
    for i in range(20):
        state = pedals.update(pose(32), True, i / 30, tuning)
    assert state.gas > .99 and state.brake == 0
    assert pedals.update(pose(32, (0,)), True, .7, tuning).gas == 0
    assert pedals.update(pose(32), False, .8, tuning).gas == 0
    assert pedals.update(pose(13), True, .9, tuning).gas == 0
    assert pedals.neutral == 10


def test_tilt_progressive_brake_reverse_and_never_both():
    tuning = Tuning(gas_limit=.7, brake_limit=.8)
    pedals = TiltPedals()
    pedals.center(0)
    for i in range(40):
        state = pedals.update(pose(-13.5), True, i / 30, tuning)
    assert state.brake == pytest.approx(.4, abs=.001) and state.gas == 0
    tuning.swap_pedals = True
    for i in range(40, 80):
        state = pedals.update(pose(-13.5), True, i / 30, tuning)
        assert not (state.gas and state.brake)
    assert state.gas == pytest.approx(.35, abs=.001)
    assert pedals.update(pose(math.nan), True, 3, tuning).gas == 0


def test_invalid_tilt_settings_rejected():
    with pytest.raises(ValueError):
        Tuning(tilt_deadzone=12, tilt_full=10).validate()


def test_rendered_camera_tilt_to_output_and_loss(tmp_path, monkeypatch):
    from cardboarddrive.controllers import OutputPump, SimulatedController
    from cardboarddrive.runtime import Runtime, render_board
    from cardboarddrive.settings import Profile
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    config = BoardConfig(marker_mm=32, radius_mm=71)
    class Camera:
        frame = render_board(config, 0, tilt=.30)
        def read(self):
            time.sleep(.03)
            return True, self.frame
        def release(self):
            pass
    camera = Camera()
    sink = SimulatedController()
    pump = OutputPump(sink)
    runtime = Runtime(Profile(board=config, tuning=Tuning(palm_pedals=True, pedal_mode="tilt")), pump)
    monkeypatch.setattr(runtime, "_open_camera", lambda: camera)
    def wait_for(predicate):
        deadline = time.monotonic() + 3
        while not predicate() and time.monotonic() < deadline:
            time.sleep(.03)
        assert predicate(), runtime.snapshot()
    try:
        runtime.start(0)
        wait_for(lambda: runtime.snapshot().pose.pitch_deg is not None)
        runtime.center()
        neutral = runtime.tilt_pedals.neutral
        pump.set_armed(True)
        camera.frame = render_board(config, 0, tilt=.75)
        wait_for(lambda: sink.gas > .85 and sink.brake == 0)
        camera.frame = render_board(config, 70, tilt=.75)
        time.sleep(.5)
        wait_for(lambda: sink.gas > .85 and sink.brake == 0)
        camera.frame = render_board(config, 70, tilt=-.15)
        wait_for(lambda: sink.brake > .85 and sink.gas == 0)
        camera.frame = np.zeros_like(camera.frame)
        wait_for(lambda: sink.gas == sink.brake == sink.value == 0)
        assert runtime.tilt_pedals.neutral == neutral
        assert not runtime.engine.needs_center
    finally:
        runtime.stop()
        pump.close()
