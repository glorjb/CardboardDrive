"""Continuous pitch pedals, centered independently from steering turn count."""
import math

from .gestures import PedalState


class TiltPedals:
    def __init__(self):
        self.neutral = None
        self.filtered = 0.0
        self.last_stamp = None

    def center(self, pitch):
        if pitch is None or not math.isfinite(pitch):
            raise ValueError("Show at least two clear markers to set pedal neutral.")
        self.neutral = pitch
        self.release()

    def release(self):
        self.filtered = 0.0
        self.last_stamp = None

    def update(self, pose, ready, stamp, tuning):
        if self.neutral is None:
            self.release()
            return PedalState(status="Set center to record neutral tilt")
        if not ready or pose.pitch_deg is None or not math.isfinite(pose.pitch_deg) or len(pose.marker_ids) < 2:
            self.release()
            return PedalState(status="Tilt pedals released - need two clear markers")
        delta = pose.pitch_deg - self.neutral
        if tuning.swap_pedals:
            delta = -delta
        dt = min(.1, max(0, stamp - self.last_stamp)) if self.last_stamp is not None else 0.0
        self.last_stamp = stamp
        # Release inside neutral immediately; do not drag one pedal into the other.
        if abs(delta) <= tuning.tilt_deadzone:
            self.filtered = 0.0
        else:
            target = math.copysign(min(1.0, (abs(delta) - tuning.tilt_deadzone) / max(1, tuning.tilt_full - tuning.tilt_deadzone)), delta)
            if target * self.filtered < 0:
                self.filtered = 0.0
            alpha = -math.expm1(-dt / .10)
            self.filtered += alpha * (target - self.filtered)
        gas = max(0.0, self.filtered) * tuning.gas_limit
        brake = max(0.0, -self.filtered) * tuning.brake_limit
        return PedalState(gas, brake, f"Tilt {delta:+.1f} deg / neutral +/-{tuning.tilt_deadzone:.0f} deg", stamp=stamp)
