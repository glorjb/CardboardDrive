import math
import time

import pytest

from cardboarddrive.controllers import OutputPump, SimulatedController
from cardboarddrive.settings import Tuning
from cardboarddrive.steering import SteeringEngine, steering_curve, wrap_angle


@pytest.mark.parametrize("angle,expected", [(0, 0), (180, -180), (-180, -180), (540, -180), (-541, 179), (361, 1)])
def test_wrapping(angle, expected):
    assert wrap_angle(angle) == expected


@pytest.mark.parametrize("direction", [-1, 1])
def test_continuous_multi_turn(direction):
    engine = SteeringEngine(Tuning(smoothing_ms=0))
    engine.update(0, 1, 0)
    engine.center(0)
    for i in range(1, 181):
        state = engine.update(wrap_angle(direction * i * 5), 1, i / 60)
    assert state.angle == pytest.approx(direction * 900)
    assert state.output == direction
    assert not state.needs_center


def test_center_at_arbitrary_pose():
    engine = SteeringEngine(Tuning(smoothing_ms=0, deadzone=0, total_range=180))
    engine.update(175, 1, 10)
    engine.center(10)
    state = engine.update(-175, 1, 10.03)
    assert state.angle == 10
    assert state.output == pytest.approx(10 / 90)


def test_requires_fresh_center_and_confidence():
    engine = SteeringEngine()
    with pytest.raises(ValueError):
        engine.center(0)
    assert engine.update(40, 0.1, 0).needs_center
    with pytest.raises(ValueError):
        engine.center(0)
    engine.update(40, 1, 1)
    with pytest.raises(ValueError):
        engine.center(2)


@pytest.mark.parametrize("mode", ["neutral", "hold"])
def test_ambiguous_gap_preserves_center_and_requires_manual_recovery(mode):
    engine = SteeringEngine(Tuning(smoothing_ms=0, loss_mode=mode, auto_resume=False))
    engine.update(0, 1, 0)
    engine.center(0)
    engine.update(30, 1, 0.05)
    assert engine.state.output > 0
    state = engine.update(30, 1, 0.5)
    assert not state.needs_center
    assert state.needs_recovery
    assert engine.center_wrapped == 0
    assert state.output == 0
    assert engine.update(40, 1, 0.53).needs_recovery
    engine.resume(0.53)
    assert engine.center_wrapped == 0
    state = engine.update(45, 1, 0.56)
    assert state.angle == 45
    assert not state.needs_center and not state.needs_recovery


@pytest.mark.parametrize("mode,held", [("neutral", False), ("hold", True)])
def test_short_loss_behavior(mode, held):
    engine = SteeringEngine(Tuning(smoothing_ms=0, loss_mode=mode))
    engine.update(0, 1, 0)
    engine.center(0)
    engine.update(20, 1, 0.03)
    state = engine.update(None, 0, 0.06)
    assert (state.output > 0) == held
    assert not state.needs_center
    state = engine.update(25, 1, 0.09)
    assert state.angle == 25
    assert not state.needs_center


def test_outliers_do_not_extend_tracking_lifetime():
    engine = SteeringEngine()
    engine.update(0, 1, 0)
    engine.center(0)
    state = engine.update(160, 1, 0.01)
    assert state.status == "Pose jump rejected"
    assert state.output == 0
    assert engine.last_seen == 0
    assert engine.update(160, 1, 0.3).needs_recovery
    assert not engine.state.needs_center


def test_brief_loss_reacquires_without_forgetting_center():
    engine = SteeringEngine(Tuning(smoothing_ms=0))
    engine.update(80, 1, 0)
    engine.center(0)
    engine.update(100, 1, 0.03)
    lost = engine.update(None, 0, 0.20)
    assert not lost.needs_center and lost.output == 0
    recovered = engine.update(105, 1, 0.25)
    assert recovered.angle == 25
    assert not recovered.needs_center and not recovered.needs_recovery
    assert engine.center_wrapped == 80


def test_two_plausible_half_turn_directions_pause_output():
    engine = SteeringEngine(Tuning(smoothing_ms=0))
    engine.update(0, 1, 0)
    engine.center(0)
    state = engine.update(180, 1, 0.2)
    assert state.needs_recovery and state.output == 0
    assert not state.needs_center


def test_no_pose_gap_clears_center_and_only_manual_clear_removes_it():
    engine = SteeringEngine()
    engine.update(25, 1, 0)
    engine.center(0)
    state = engine.update(None, 0, 10)
    assert engine.center_wrapped == 25
    assert not state.needs_center
    engine.invalidate()
    assert engine.needs_center and engine.center_wrapped is None


def test_resume_requires_a_fresh_pose():
    engine = SteeringEngine()
    with pytest.raises(ValueError, match="Set center"):
        engine.resume(0)
    engine.update(0, 1, 0)
    engine.center(0)
    with pytest.raises(ValueError, match="clear marker"):
        engine.resume(1)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_nonfinite_input_fails_neutral(bad):
    engine = SteeringEngine()
    assert engine.update(bad, 1, 1).output == 0
    assert steering_curve(bad, Tuning()) == 0


@pytest.mark.parametrize("exponent", [0.4, 1.0, 2.2])
def test_curve_symmetric_monotonic_clamped(exponent):
    tuning = Tuning(exponent=exponent, sensitivity=1.3)
    previous = 0
    for angle in range(0, 1000):
        value = steering_curve(angle, tuning)
        assert 0 <= value <= 1
        assert value >= previous
        assert steering_curve(-angle, tuning) == pytest.approx(-value)
        previous = value


def test_deadzone_inversion_maximum_and_measured_locks():
    tuning = Tuning(total_range=180, deadzone=0.1, left_lock=100, right_lock=200, max_output=0.8)
    assert steering_curve(20, tuning) == 0
    assert steering_curve(-10, tuning) == 0
    assert steering_curve(200, tuning) == 0.8
    assert steering_curve(-100, tuning) == -0.8
    tuning.invert = True
    assert steering_curve(200, tuning) == -0.8


def test_time_based_smoothing_independent_of_frame_rate():
    def simulate(hz):
        engine = SteeringEngine(Tuning(smoothing_ms=100, total_range=180, deadzone=0, adaptive_smoothing=False))
        engine.update(0, 1, 0)
        engine.center(0)
        for i in range(1, hz + 1):
            engine.update(min(20, i * 20 / (hz * 0.1)), 1, i / hz)
        return engine.state.output
    assert simulate(30) == pytest.approx(simulate(60), abs=0.00002)


def test_watchdog_neutralizes_stale_producer_and_disarm():
    sink = SimulatedController()
    pump = OutputPump(sink, timeout=0.05)
    try:
        pump.set_armed(True)
        pump.publish(0.75)
        deadline = time.monotonic() + 0.2
        while sink.value != 0.75 and time.monotonic() < deadline:
            time.sleep(0.005)
        assert sink.value == 0.75
        time.sleep(0.08)
        assert sink.value == 0
        pump.publish(-0.8)
        pump.set_armed(False)
        assert sink.value == 0
    finally:
        pump.close()
    assert sink.value == 0

