import json
import math

import pytest

from cardboarddrive.settings import BoardConfig, Profile, Tuning


def test_profile_persists_calibration_tuning_layout(tmp_path):
    profile = Profile("Custom truck", Tuning(total_range=900, exponent=1.4, left_lock=400, right_lock=420), BoardConfig(paper_mm=57))
    path = tmp_path / "profile.json"
    profile.save(path)
    restored = Profile.load(path)
    assert restored == profile
    assert "center" not in json.loads(path.read_text())


@pytest.mark.parametrize("field,value", [("total_range", 0), ("deadzone", 1), ("sensitivity", math.nan), ("exponent", math.inf), ("left_lock", -10), ("loss_mode", "forever")])
def test_invalid_tuning(field, value):
    tuning = Tuning()
    setattr(tuning, field, value)
    with pytest.raises(ValueError):
        tuning.validate()


@pytest.mark.parametrize("config", [BoardConfig(marker_mm=55), BoardConfig(diameter_mm=100), BoardConfig(radius_mm=25), BoardConfig(paper_mm=math.nan)])
def test_impossible_layout(config):
    with pytest.raises(ValueError):
        config.validate()

