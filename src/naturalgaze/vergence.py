"""Horizontal binocular dynamics in degrees. See docs/vergence.md for sources."""

from math import e, exp, hypot, isfinite, tanh


class Vergence:
    """Causal, per-character vergence state. Positive angles mean convergence.

    Initialize at the geometric demand of the first fixation. Advance at the
    motion solver's rate, including during holds. The output includes a small
    saccadic transient that does not feed back into depth tracking.
    """

    def __init__(self, initial: float):
        if not isfinite(initial):
            raise ValueError("initial vergence must be finite")
        self.angle = self._alignment = initial
        self._velocity = 0.0

    def step(
        self,
        dt: float,
        demand: float,
        yaw_speed: float,
        pitch_speed: float,
        *,
        saccading: bool,
        compensation: float = 0.0,
    ) -> float:
        """Advance by dt seconds and return the total horizontal vergence.

        demand is the desired left minus right yaw at the current head pose.
        compensation is the change in that demand due to the head alone over
        this interval, in degrees. Speeds are the ocular saccade component in
        degrees/s, positive right and up. Apply any sensory delay upstream.
        """
        if dt <= 0 or not all(map(isfinite, (dt, demand, yaw_speed, pitch_speed, compensation))):
            raise ValueError("vergence inputs must be finite and dt positive")

        # Carry existing alignment with the head. Only a residual depth error
        # needs the slower response, even when the head moves during a shift.
        error = demand - (self._alignment + compensation)
        # A critically damped step of size A peaks at A * omega / e.
        omega = e * (7.9 if error >= 0 else 5.7)  # Maxwell & King (1992)
        boost = transient = 0.0
        if saccading:
            # Busettini & Mays (2005) inspired error x burst interaction.
            # The saturation, weights and transient shape are animation choices.
            speed = hypot(yaw_speed, 0.42 * pitch_speed)
            boost = (24.0 if error >= 0 else 21.0) * tanh(speed / 280.0)

            # Either horizontal direction produces brief divergence. Up
            # generally does too, while down produces transient convergence.
            v = (abs(yaw_speed) + 0.32 * pitch_speed) / 480.0
            transient = -0.9 * v * abs(v) / (1.0 + v * v)

        # Exact update at constant demand and burst over the tick. Boost
        # contracts both error and stored velocity, so the slow response
        # cannot continue at full strength after a saccade closed the gap.
        decay = exp(-(omega + boost) * dt)
        change = (omega * error - self._velocity) * dt
        remaining = (error + change) * decay
        self._velocity = (self._velocity + omega * change) * decay
        if abs(remaining) < 0.001 and abs(self._velocity) < 0.02:
            remaining = self._velocity = 0.0
        self._alignment = demand - remaining
        self.angle = self._alignment + transient
        return self.angle
