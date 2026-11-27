import threading
import time

import numpy as np
import pytest

from cardboarddrive.controllers import OutputPump, SimulatedController
from cardboarddrive.gestures import Hand, GestureWorker, PedalFilter, open_palm
from cardboarddrive.settings import Tuning
from cardboarddrive.steering import SteeringEngine


def test_auto_recovery_keeps_original_center_and_nearest_turn():
    engine = SteeringEngine(Tuning(auto_resume=True, smoothing_ms=0))
    engine.update(80, 1, 0)
    engine.center(0)
    for i in range(1, 41):
        engine.update(80 + i * 10, 1, i * .03)
    assert engine.angle == 400
    assert engine.update(125, 1, 3).needs_recovery
    assert engine.update(126, 1, 3.03).needs_recovery
    assert not engine.update(127, 1, 3.07).needs_recovery
    assert engine.center_wrapped == 80
    assert engine.angle == 407
    assert engine.update(128, 1, 3.1).tracking


def test_auto_recovery_requires_consecutive_good_frames_and_never_auto_centers():
    engine = SteeringEngine(Tuning(auto_resume=True))
    for i in range(10):
        assert engine.update(80, 1, i).needs_center
    engine.center(9)
    engine.update(85, 1, 11)
    engine.update(None, 0, 11.03)
    assert engine.update(85, 1, 11.06).needs_recovery
    assert engine.update(85, 1, 11.10).needs_recovery
    assert not engine.update(85, 1, 11.14).needs_recovery


@pytest.mark.parametrize("right,left", [(False, False), (True, False), (False, True), (True, True)])
def test_all_four_pedal_combinations_debounce_and_release(right, left):
    f = PedalFilter()
    tuning = Tuning(gas_limit=.7, brake_limit=.9)
    hands = (Hand("Right", right, ()), Hand("Left", left, ()))
    assert f.update(hands, 1, tuning).gas == 0
    assert f.update(hands, 1.1, tuning).brake == 0
    for i in range(2, 6):
        state = f.update(hands, 1 + i * .1, tuning)
    assert state.gas == pytest.approx(.7 if right else 0)
    assert state.brake == pytest.approx(.9 if left else 0)
    release = f.update((), 1.6, tuning)
    assert release.gas == release.brake == 0


def test_stale_hand_gap_restarts_confirmation_and_swap():
    f = PedalFilter()
    tuning = Tuning(swap_pedals=True)
    hands = (Hand("Left", True, ()),)
    for i in range(6):
        state = f.update(hands, i * .1, tuning)
    assert state.gas == 1 and state.brake == 0
    assert f.update(hands, 2, tuning).gas == 0


def test_palm_geometry_is_rotation_invariant_and_rejects_curled_fingers():
    points = np.zeros((21, 2))
    for x, mcp, pip, tip in [(10, 5, 6, 8), (20, 9, 10, 12), (30, 13, 14, 16), (40, 17, 18, 20)]:
        points[mcp], points[pip], points[tip] = (x, 30), (x, 60), (x, 100)
    assert open_palm(points)
    assert open_palm(points @ np.array([[0, -1], [1, 0]]))
    points[8] = (10, 35)
    assert not open_palm(points)
    assert not open_palm(np.full((21, 2), np.nan))


def test_watchdog_releases_stale_hands_even_with_fresh_steering():
    sink = SimulatedController()
    pump = OutputPump(sink)
    try:
        pump.set_armed(True)
        stamp = time.monotonic()
        pump.publish(.5, 1, 1, stamp)
        time.sleep(.03)
        assert sink.gas == sink.brake == 1
        pump.publish(.5, 1, 1, stamp - 1)
        time.sleep(.03)
        assert sink.value == .5 and sink.gas == sink.brake == 0
        pump.publish(.5, 1, 1, time.monotonic())
        pump.set_armed(False)
        assert sink.value == sink.gas == sink.brake == 0
    finally:
        pump.close()


def test_reset_discards_inflight_hand_result():
    started, finish = threading.Event(), threading.Event()
    class Detector:
        def detect(self, frame, stamp):
            started.set()
            finish.wait(1)
            return (Hand("Right", True, ()),)
        def close(self):
            pass
    worker = GestureWorker(Detector)
    try:
        worker.submit(None, time.monotonic(), Tuning())
        assert started.wait(1)
        worker.reset()
        finish.set()
        time.sleep(.03)
        assert not worker.snapshot(time.monotonic()).hands
    finally:
        finish.set()
        worker.close()
