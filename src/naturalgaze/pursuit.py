"""World-space smooth pursuit and ballistic catch-up movements.

Inputs and outputs are *unwrapped* (right, up) angles in degrees. Internally a
complex number packs these axes as real and imaginary components so magnitude
limits, delays and pulse timings apply to a single 2-D movement. No head state
belongs here. The pose solver transforms the result into each moving orbit.

See docs/pursuit.md for the experiments and animation choices.
"""

from collections import deque
from math import exp, isfinite

from .geometry import Pair, ease
from .head import main_sequence


_LATENCY = 0.090          # s from target motion to smooth response
_TAU = 0.026              # s for velocity error to decrease by a factor of e
_MAX_ACCEL = 500.0        # deg/s², smooth component only
_MAX_SPEED = 55.0         # deg/s, smooth component only
_MISS = 1.4               # deg, estimated miss needed to prepare a correction
_PREPARATION = 0.125      # s outside the smooth-tracking zone


def _limit(vector: complex, maximum: float) -> complex:
    length = abs(vector)
    return vector if length <= maximum else vector * (maximum / length)


def _predicted_miss(error: complex, slip: complex) -> complex:
    """Estimate the miss in 100 ms unless the trajectories already converge."""
    if abs(slip) > 1e-8:
        # Closest approach of the two rays in the yaw/pitch plane. A crossing
        # along one axis alone must not suppress a large perpendicular miss.
        crossing = -(error / slip).real
        if 0.040 <= crossing <= 0.180 and abs(error + crossing * slip) < _MISS:
            return 0j
    return error + 0.100 * slip


class Pursuit:
    """One continuous track from a settled fixation at (0, 0).

    Call step with the next angular offset, leaving target selection and large
    gaze shifts to the caller. Continue with constant samples to settle. The
    returned position includes catch-ups. Only their contribution appears in
    saccade_velocity. Both public velocities are in degrees per second.
    """

    def __init__(self) -> None:
        self._time = 0.0
        self._history = deque([(0.0, 0j)])
        self._gaze = 0j
        self._smooth = 0j
        self._last_motion = self._accel = 0j
        self._moving_time = 0.0
        self._preparation = 0.0
        self._miss = 0j
        self._pulse = 0j
        self._duration = self._elapsed = 0.0
        self.velocity = (0.0, 0.0)
        self.saccade_velocity = (0.0, 0.0)
        self.saccading = False
        self.count = 0

    def step(self, dt: float, target: Pair) -> Pair:
        """Advance by dt seconds. For best timing supply samples at 240+ Hz."""
        if not isfinite(dt) or dt <= 0 or len(target) != 2 or not all(map(isfinite, target)):
            raise ValueError("Expected positive finite dt and finite target angles")
        goal = complex(*target)
        start = self._history[-1][1]
        speed = (goal - start) / dt
        error = start - self._gaze
        self._time += dt
        self._history.append((self._time, goal))
        if self._moving_time or abs(speed) > 1e-8:
            self._moving_time += dt

        # The smooth system keeps accelerating throughout the corrective pulse.
        pulse = self._correction(dt, error, _limit(speed - self._smooth, 150.0))
        position, motion = self._delayed_motion()
        desired = self._predict(dt, position, motion)
        change = (desired - self._smooth) * (1.0 - exp(-dt / _TAU))
        self._smooth += _limit(change, _MAX_ACCEL * dt)
        self._gaze += self._smooth * dt + pulse

        # Make a sustained stationary target an exact lock once both the
        # residual and velocity are subvisual. Never snap during a saccade.
        if (not pulse and not speed and not motion and position == goal
                and abs(self._gaze - goal) < 0.003 and abs(self._smooth) < 0.08):
            self._gaze = goal
            self._smooth = 0j
            self._moving_time = 0.0

        self.saccading = bool(pulse)
        self.saccade_velocity = pulse.real / dt, pulse.imag / dt
        self.velocity = self._smooth.real, self._smooth.imag
        return self._gaze.real, self._gaze.imag

    def _delayed_motion(self) -> tuple[complex, complex]:
        """Interpolate the trajectory available to smooth pursuit."""
        observed = self._time - _LATENCY
        if observed <= 0:
            return 0j, 0j
        while self._history[1][0] < observed:
            self._history.popleft()
        (a, start), (b, end) = self._history[0], self._history[1]
        velocity = (end - start) / (b - a)
        return start + velocity * (observed - a), velocity

    def _predict(self, dt: float, position: complex, motion: complex) -> complex:
        """Extrapolate the delayed estimate through a gently curving path."""
        delta = motion - self._last_motion
        # A sharp velocity step gives no evidence of continuing acceleration.
        if not motion or not self._last_motion or abs(delta) > 8.0:
            self._accel = 0j
        else:
            self._accel += (delta / dt - self._accel) * (1.0 - exp(-dt / 0.030))
        self._last_motion = motion
        lead = _LATENCY * _limit(self._accel, 220.0)
        estimate = position + _LATENCY * (motion + 0.5 * lead)
        # Let velocity drive the first ~100 ms of moving-target pursuit,
        # independent of an initial position step. Correct residual errors
        # more strongly as the target comes to rest.
        gain = 3.0 * ease((self._moving_time - _LATENCY - 0.100) / 0.100)
        feedback = gain + (10.0 - gain) * max(0.0, 1.0 - abs(motion) / 4.0)
        desired = 0.98 * (motion + lead) + feedback * (estimate - self._gaze)
        return _limit(desired, _MAX_SPEED)

    def _correction(self, dt: float, error: complex, slip: complex) -> complex:
        """Accumulate evidence, reassess amplitude at launch, then coast."""
        if self._elapsed >= self._duration:
            miss = _predicted_miss(error, slip)
            if abs(miss) < _MISS:
                self._preparation = 0.0
                return 0j
            if (miss.conjugate() * self._miss).real < 0.0:
                self._preparation = 0.0
            self._miss = miss
            self._preparation += dt
            if self._preparation < _PREPARATION or self._moving_time < 0.170:
                return 0j
            self._preparation = 0.0
            # Estimate the residual at landing using position AND velocity
            # error at launch. Correct only the component pursuit will miss.
            arrival = main_sequence(abs(error))
            self._pulse = _limit(0.97 * (error + arrival * slip), 50.0)
            if abs(self._pulse) < 0.25:
                return 0j
            self._duration = main_sequence(abs(self._pulse))
            self._elapsed = 0.0
            self.count += 1

        u = self._elapsed / self._duration
        self._elapsed = min(self._elapsed + dt, self._duration)
        return self._pulse * (ease(self._elapsed / self._duration) - ease(u))
