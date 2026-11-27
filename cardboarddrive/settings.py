from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import math
import os
from pathlib import Path
import re


def data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    path = base / "DriveBoard"
    old = base / "CardboardDrive"                      # the app was called CardboardDrive up to 0.1.2
    if not path.exists() and old.is_dir():
        import shutil
        shutil.copytree(old, path)              # keep profiles and calibration from before the rename
    path.mkdir(parents=True, exist_ok=True)
    return path


@dataclass
class BoardConfig:
    diameter_mm: float = 250.0
    marker_mm: float = 38.0
    radius_mm: float = 55.0
    paper_mm: float = 58.0
    dpi: int = 203

    def validate(self):
        for name, low, high in [("diameter_mm", 100, 1000), ("marker_mm", 15, 100),
                                ("radius_mm", 20, 450), ("paper_mm", 40, 120), ("dpi", 150, 600)]:
            value = getattr(self, name)
            if not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}.")
        if self.marker_mm + 8 > self.paper_mm - 4:
            raise ValueError("Marker plus 4 mm white margins must fit the printable paper width (paper minus 4 mm).")
        if math.hypot(self.radius_mm + self.marker_mm / 2 + 4, self.marker_mm / 2 + 4) > self.diameter_mm / 2:
            raise ValueError("Markers and their white margins extend beyond the cardboard. Reduce center radius or marker size.")
        if self.radius_mm * math.sqrt(2) < (self.marker_mm + 8) * math.sqrt(2):
            raise ValueError("The marker white margins overlap. Increase center radius.")


@dataclass
class Tuning:
    total_range: float = 540.0
    deadzone: float = 0.015
    sensitivity: float = 1.0
    exponent: float = 1.0
    smoothing_ms: float = 80.0
    adaptive_smoothing: bool = True
    auto_resume: bool = True
    palm_pedals: bool = False
    pedal_mode: str = "tilt"
    tilt_deadzone: float = 5.0
    tilt_full: float = 22.0
    swap_pedals: bool = False
    gas_limit: float = 1.0
    brake_limit: float = 1.0
    invert: bool = False
    max_output: float = 1.0
    loss_timeout_ms: float = 250.0
    loss_mode: str = "neutral"  # neutral immediately, or hold until the timeout
    max_speed_dps: float = 1000.0
    min_confidence: float = 0.30
    left_lock: float | None = None
    right_lock: float | None = None

    def validate(self):
        bounds = {"total_range": (30, 2160), "deadzone": (0, 0.3), "sensitivity": (0.1, 3),
                  "exponent": (0.2, 3), "smoothing_ms": (0, 500), "max_output": (0.1, 1),
                  "loss_timeout_ms": (50, 2000), "max_speed_dps": (180, 3000), "min_confidence": (0.1, 1),
                  "gas_limit": (0.1, 1), "brake_limit": (0.1, 1)}
        bounds.update(tilt_deadzone=(2, 15), tilt_full=(10, 45))
        for name, (low, high) in bounds.items():
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}.")
        for name in ("left_lock", "right_lock"):
            value = getattr(self, name)
            if value is not None and (not math.isfinite(value) or not 5 <= value <= 1080):
                raise ValueError("Calibrated locks must be 5 to 1080 degrees from center.")
        if self.loss_mode not in ("neutral", "hold"):
            raise ValueError("Unknown tracking-loss mode.")
        if not isinstance(self.adaptive_smoothing, bool):
            raise ValueError("Adaptive smoothing must be true or false.")
        for name in ("auto_resume", "palm_pedals", "swap_pedals"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be true or false.")
        if self.pedal_mode not in ("tilt", "palms"):
            raise ValueError("Unknown pedal mode.")
        if self.tilt_full <= self.tilt_deadzone:
            raise ValueError("Full pedal tilt must exceed the neutral dead zone.")


@dataclass
class Profile:
    name: str = "BeamNG.drive"
    tuning: Tuning = field(default_factory=Tuning)
    board: BoardConfig = field(default_factory=BoardConfig)
    mirror: bool = True

    def validate(self):
        self.tuning.validate()
        self.board.validate()
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 80:
            raise ValueError("Profile name must contain 1 to 80 characters.")

    def save(self, path: Path):
        self.validate()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({"schema": 1, **asdict(self)}, indent=2), encoding="utf-8")
        temp.replace(path)

    @classmethod
    def load(cls, path: Path) -> Profile:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if raw.get("schema") != 1:
            raise ValueError("Unsupported profile version.")
        profile = cls(raw["name"], Tuning(**raw["tuning"]), BoardConfig(**raw["board"]), bool(raw.get("mirror", True)))
        profile.validate()
        return profile


def profile_path(name: str) -> Path:
    safe = re.sub(r"[^\w .-]", "_", name).strip(" .") or "profile"
    return data_dir() / "profiles" / f"{safe}.json"

