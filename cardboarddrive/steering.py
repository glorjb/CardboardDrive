"""Clockwise-positive degrees, time-based filtering, and fail-closed turn counting."""
from __future__ import annotations

from dataclasses import dataclass
import math

from .settings import Tuning
from .filters import AdaptiveAngleFilter


def wrap_angle(angle: float) -> float:
    return (angle + 180.0) % 360.0 - 180.0


def steering_curve(angle: float, tuning: Tuning) -> float:
    if not math.isfinite(angle):
        return 0.0
    limit = (tuning.right_lock if angle >= 0 else tuning.left_lock) or tuning.total_range / 2
    magnitude = min(1.0, abs(angle) / limit)
    magnitude = max(0.0, (magnitude - tuning.deadzone) / (1.0 - tuning.deadzone))
    magnitude = min(1.0, magnitude ** tuning.exponent * tuning.sensitivity) * tuning.max_output
    return math.copysign(magnitude, angle) * (-1 if tuning.invert else 1)


@dataclass(frozen=True)
class SteeringState:
    angle: float = 0.0
    output: float = 0.0
    confidence: float = 0.0
    status: str = "Center calibration required"
    needs_center: bool = True
    tracking: bool = False
    raw_angle: float = 0.0
    needs_recovery: bool = False


class SteeringEngine:
    def __init__(self, tuning: Tuning | None = None):
        self.tuning = tuning or Tuning()
        self.last_wrapped: float | None = None
        self.last_seen: float | None = None
        self.last_update: float | None = None
        self.angle = 0.0
        self.filtered = 0.0
        self.angle_filter = AdaptiveAngleFilter()
        self.center_reason = "Center calibration required"
        self.needs_recovery = False
        self.center_wrapped: float | None = None
        self.needs_center = True
        self.observed: tuple[float, float] | None = None
        self.state = SteeringState()
        self.recovery_samples = []

    @property
    def ambiguity_seconds(self) -> float:
        # Freshness for a calibration action, not an automatic calibration reset.
        return min(self.tuning.loss_timeout_ms / 1000, 170 / self.tuning.max_speed_dps)

    def invalidate(self):
        self.recovery_samples = []
        self.needs_center = True
        self.filtered = 0.0
        self.observed = None
        self.angle_filter.reset()
        self.center_reason = "Center calibration required"
        self.needs_recovery = False
        self.center_wrapped = None
        self.state = SteeringState(angle=self.angle, status="Center calibration required")

    def center(self, now: float):
        self.recovery_samples = []
        if self.observed is None or now - self.observed[1] > self.ambiguity_seconds:
            raise ValueError("Show at least one clear marker to the camera before centering.")
        self.last_wrapped, self.last_seen = self.observed
        self.center_wrapped = self.last_wrapped
        self.angle = self.filtered = 0.0
        self.angle_filter.reset()
        self.center_reason = ""
        self.last_update = now
        self.needs_center = False
        self.needs_recovery = False
        self.state = SteeringState(status="Centered", needs_center=False, tracking=True)

    def resume(self, now: float):
        """Explicit user confirmation that no unseen full turn occurred.

        This preserves the existing center reference. It never silently guesses
        the turn count after ambiguous motion.
        """
        if self.needs_center:
            raise ValueError("Set center first.")
        if self.observed is None or now - self.observed[1] > self.ambiguity_seconds:
            raise ValueError("Show a clear marker before confirming the last turn.")
        wrapped, stamp = self.observed
        self.angle += wrap_angle(wrapped - self.last_wrapped)
        self.last_wrapped, self.last_seen = wrapped, stamp
        self.last_update = now
        self.angle_filter.reset(self.angle)
        self.filtered = 0.0
        self.needs_recovery = False
        self.recovery_samples = []
        self.state = SteeringState(self.angle, 0, 0, "Center saved - turn confirmed", False, True, self.angle)

    def _recover(self, wrapped, confidence, now):
        if self.tuning.auto_resume:
            if self.recovery_samples:
                previous, stamp = self.recovery_samples[-1]
                if now - stamp > 0.15 or abs(wrap_angle(wrapped - previous)) > self.tuning.max_speed_dps * (now - stamp) + 5:
                    self.recovery_samples = []
            self.recovery_samples.append((wrapped, now))
            if len(self.recovery_samples) >= 3 and now - self.recovery_samples[0][1] >= 0.06:
                self.resume(now)
                self.state = SteeringState(self.angle, 0, confidence, "Auto-resumed nearest turn; center saved", False, True, self.angle)
                return self.state
        self.filtered = 0.0
        message = "Reacquiring nearest turn; center saved" if self.tuning.auto_resume else "Center saved - turn count uncertain; confirm last turn or recenter"
        self.state = SteeringState(self.state.angle, 0, confidence, message, False, False, self.angle, True)
        return self.state

    def update(self, wrapped: float | None, confidence: float, now: float) -> SteeringState:
        dt = max(0.0, now - self.last_update) if self.last_update is not None else 0.0
        self.last_update = now
        valid = wrapped is not None and math.isfinite(wrapped) and math.isfinite(confidence) and confidence >= self.tuning.min_confidence
        gap = now - self.last_seen if self.last_seen is not None else math.inf
        if valid:
            wrapped = wrap_angle(wrapped)
            self.observed = (wrapped, now)
        if self.needs_center:
            self.filtered = 0.0
            self.state = SteeringState(self.angle_filter.value if self.tuning.adaptive_smoothing else self.angle,
                                       0, confidence if valid else 0, self.center_reason, True, valid, self.angle)
            return self.state
        if not valid:
            self.recovery_samples = []
            hold = self.tuning.loss_mode == "hold" and gap < self.tuning.loss_timeout_ms / 1000
            if not hold:
                self.filtered = 0.0
            self.state = SteeringState(self.state.angle, self.filtered, 0, "Tracking lost - holding briefly; center saved" if hold else "Tracking lost - neutral; center saved", False, False, self.angle, self.needs_recovery)
            return self.state
        if self.needs_recovery:
            return self._recover(wrapped, confidence, now)
        delta = wrap_angle(wrapped - self.last_wrapped)
        reachable = self.tuning.max_speed_dps * max(gap, 0.001) + 5
        first_turn = math.ceil((-reachable - delta) / 360)
        last_turn = math.floor((reachable - delta) / 360)
        if first_turn > last_turn:
            # Do not advance last_seen on an outlier; persistent bad poses will time out.
            self.filtered = 0.0
            self.state = SteeringState(self.state.angle, 0, 0, "Pose jump rejected", False, False, self.angle)
            return self.state
        if first_turn != last_turn:
            self.needs_recovery = True
            return self._recover(wrapped, confidence, now)
        self.angle += delta + 360 * first_turn
        self.last_wrapped, self.last_seen = wrapped, now
        stable_angle = self.angle_filter.update(self.angle, max(0, gap), self.tuning.smoothing_ms) if self.tuning.adaptive_smoothing else self.angle
        target = steering_curve(stable_angle, self.tuning)
        if self.tuning.adaptive_smoothing:
            self.filtered = target
        else:
            self.angle_filter.reset(self.angle)
            alpha = 1.0 if self.tuning.smoothing_ms == 0 else -math.expm1(-dt * 1000 / self.tuning.smoothing_ms)
            self.filtered += alpha * (target - self.filtered)
        self.state = SteeringState(stable_angle, self.filtered, confidence, "Tracking", False, True, self.angle)
        return self.state

