"""Speed-adaptive low-pass filtering of unwrapped steering angles.

The 1 Euro algorithm is described by Casiez, Roussel and Vogel (CHI 2012):
https://gery.casiez.net/1euro/
This implementation operates in degrees, after angle unwrapping.
"""
import math


class AdaptiveAngleFilter:
    def __init__(self):
        self.reset()

    def reset(self, value: float = 0.0):
        self.value = self.last_raw = value
        self.velocity = 0.0

    def update(self, value: float, dt: float, smoothing_ms: float) -> float:
        if smoothing_ms <= 0:
            self.reset(value)
            return value
        if dt <= 0:
            return self.value
        derivative = (value - self.last_raw) / dt
        derivative_alpha = dt / (dt + 1 / (2 * math.pi))
        self.velocity += derivative_alpha * (derivative - self.velocity)
        min_cutoff = 1 / (2 * math.pi * smoothing_ms / 1000)
        cutoff = min_cutoff + 0.04 * abs(self.velocity)
        alpha = dt / (dt + 1 / (2 * math.pi * cutoff))
        self.value += alpha * (value - self.value)
        self.last_raw = value
        return self.value

