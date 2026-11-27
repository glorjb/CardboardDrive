import statistics

import pytest

from cardboarddrive.filters import AdaptiveAngleFilter
from cardboarddrive.settings import Tuning
from cardboarddrive.steering import SteeringEngine


def test_small_alternating_jitter_is_reduced():
    filt = AdaptiveAngleFilter()
    raw = [1.5 if i % 2 else -1.5 for i in range(180)]
    result = [filt.update(value, 1 / 30, 80) for value in raw]
    assert statistics.pstdev(result[30:]) < statistics.pstdev(raw[30:]) * 0.35


def test_fast_turn_reduces_filter_lag():
    filt = AdaptiveAngleFilter()
    value = 0
    for i in range(1, 61):
        value = filt.update(i * 10, 1 / 30, 80)
    assert 0 <= 600 - value < 7


def test_filter_uses_unwrapped_angles_and_reset_is_immediate():
    filt = AdaptiveAngleFilter()
    filt.reset(179)
    assert filt.update(181, 1 / 30, 80) > 179
    filt.reset(0)
    assert filt.value == 0
    assert filt.update(45, 1 / 30, 0) == 45


def test_smoothed_gauge_and_output_share_the_filtered_angle():
    engine = SteeringEngine(Tuning(total_range=180, deadzone=0, smoothing_ms=80))
    engine.update(0, 1, 0)
    engine.center(0)
    state = engine.update(20, 1, 1 / 30)
    assert state.raw_angle == 20
    assert 0 < state.angle < state.raw_angle
    assert state.output == pytest.approx(state.angle / 90)
    engine.update(None, 0, 0.06)
    assert engine.state.output == 0  # Filtering never delays neutral on loss.


def test_zero_smoothing_returns_raw_angle():
    engine = SteeringEngine(Tuning(smoothing_ms=0))
    engine.update(0, 1, 0)
    engine.center(0)
    state = engine.update(20, 1, 1 / 30)
    assert state.angle == state.raw_angle == 20
