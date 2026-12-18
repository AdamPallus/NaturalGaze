"""Deterministic binocular motion. Playback cadence is separate from the simulation."""
from __future__ import annotations

from dataclasses import dataclass
from math import cos, floor, hypot, isfinite, radians, sin
from typing import Callable

from .alignment import Strabismus
from .geometry import (Head, ORIGIN, Pair, Pose, Vec, add, bearing, direction, ease,
                       interpolate_rotation, lerp, normalize, point, sub, times, wrap)
from .head import Director, main_sequence
from .pursuit import Pursuit
from .vergence import Vergence

RATE = 480


@dataclass(frozen=True)
class _Cue:
    time: float
    target: Vec | Callable[[float], Vec]
    follow: float


def _time(t):
    if not isfinite(t) or t < 0:
        raise ValueError("time must be finite and nonnegative")
    return t


def _follow(value):
    if not 0 <= value <= 1:
        raise ValueError("follow must be between 0 and 1")
    return value


def _error(a: Pair, b: Pair) -> Pair:
    return wrap(a[0]-b[0]), a[1]-b[1]


class Gaze:
    """Author a shot. Times are motion onsets, in seconds. Set the first fixation at 0.

    A head callback supplies an existing performance. Otherwise initial is the
    starting yaw/pitch, neck the vector from the pivot to the eyes at rest,
    and follow scales the automatically generated head turns.
    """
    def __init__(self, *, ipd: float = .064, head: Callable[[float], Head] | None = None,
                 initial: Pair = (0., 0.), neck: Vec = ORIGIN, follow: float = 1.,
                 strabismus: Strabismus | None = None):
        if not isfinite(ipd) or ipd <= 0:
            raise ValueError("ipd must be a positive distance in metres")
        if head is not None and not callable(head):
            raise TypeError("head must be a function of seconds returning a Head")
        if head is not None and (any(initial) or any(neck)):
            raise ValueError("head already supplies the center and rotation, omit initial and neck")
        if len(initial) != 2 or not all(map(isfinite, initial)):
            raise ValueError("initial needs two finite angles in degrees")
        if strabismus is not None and not isinstance(strabismus, Strabismus):
            raise TypeError("strabismus must be a Strabismus configuration")
        self.ipd, self.head, self.initial = ipd, head, tuple(initial)
        self.neck, self.follow, self.strabismus = point(neck), _follow(follow), strabismus
        self._cues: list[_Cue] = []
        self._switches: list[tuple[float, str]] = []

    def _add(self, t, target, follow):
        if self._cues and t <= self._cues[-1].time:
            raise ValueError("look and track times must be strictly increasing")
        self._cues.append(_Cue(_time(t), target, self.follow if follow is None else _follow(follow)))
        return self

    def look(self, time: float, target: Vec, *, follow=None) -> Gaze:
        """Acquire a stationary world point, then hold until the next cue."""
        return self._add(time, point(target), follow)

    def track(self, time: float, target: Callable[[float], Vec], *, follow=None) -> Gaze:
        """Acquire and follow a continuous target supplied as a function of shot time."""
        if not callable(target):
            raise TypeError("track needs a function returning XYZ at global time t")
        return self._add(time, target, follow)

    def switch(self, time: float, eye: str) -> Gaze:
        """Transfer fixation without changing the attended target."""
        if self.strabismus is None or eye not in ('left', 'right'):
            raise ValueError("switch requires strabismus and 'left' or 'right'")
        if self._switches and time <= self._switches[-1][0]:
            raise ValueError("switch times must be strictly increasing")
        _time(time)
        previous = self._switches[-1][1] if self._switches else self.strabismus.fixating
        if previous != eye:
            self._switches.append((time, eye))
        return self

    def sample(self, duration: float, fps: float = 60.) -> list[Pose]:
        """Sample at n/fps through duration, including an exact endpoint on the grid."""
        return self._sample(duration, fps, Director(self.initial, self.neck, self.follow))

    def _sample(self, duration, fps, director):
        if not self._cues or self._cues[0].time != 0:
            raise ValueError("start with look(0, point) or track(0, path)")
        if not 0 < fps <= RATE:
            raise ValueError(f"fps must be positive and at most {RATE}")
        count = floor(_time(duration)*fps+1e-9)+1
        solve = _Shot(self, director)
        a = b = solve.step(0.)
        result = [a]
        tick = 0
        for n in range(1, count):
            t = min(duration, n/fps)
            while b.time < t-1e-12:
                tick += 1
                a, b = b, solve.step(min(duration, tick/RATE))
            result.append(b if abs(t-b.time) < 1e-12 else _between(a, b, t, self))
        return result


def _between(a, b, t, plan):
    u = (t-a.time)/(b.time-a.time)
    event = a if u < .5 else b
    head = (plan.head(t) if plan.head else
            Head(lerp(a.center, b.center, u), interpolate_rotation(a.head, b.head, u)))
    # Query the exact key on either side of a discontinuous target step.
    cue = next(c for c in reversed(plan._cues) if c.time <= t)
    target = point(cue.target(t)) if callable(cue.target) else cue.target
    rays = [normalize(lerp(x, y, u)) for x, y in zip((a.left, a.right), (b.left, b.right))]
    # Preserve a locked eye at off-grid film frames, including sharp corners
    # in externally sampled head animation. Moving eyes keep their trajectory.
    if a.target == b.target == target:
        demands = head.demands(target, plan.ipd)
        for i, (x, y) in enumerate(zip(a.errors(plan.ipd), b.errors(plan.ipd))):
            if max(x, y) < 1e-8:
                rays[i] = direction(*demands[i])
    vergence = bearing(rays[0])[0]-bearing(rays[1])[0]
    return Pose(t, head.center, head.rotation, *rays, target, vergence,
                event.saccade, event.fixating, event.limited)


class _Shot:
    def __init__(self, plan, director):
        self.plan = plan
        self.director = director
        self.head = plan.head(0.) if plan.head else self.director.pose()
        self.index = self.switch_index = -1
        self.eye = plan.strabismus.fixating if plan.strabismus else 'both'
        self.weight = float(self.eye == 'right')
        self.until = self.last = 0.
        self.gaze = self.delta = (0., 0.)
        self.land = 0.

    def _select(self, target, tracking):
        self.reference = self.head.center
        self.start = self.previous = bearing(sub(target, self.reference))
        self.path = (0., 0.)
        self.tracker = Pursuit() if tracking else None
        self.director.follow = self.plan._cues[self.index].follow
        self.prior = 0.
        if self.index == 0:
            self.vergence = Vergence(self.head.demands(target, self.plan.ipd)[2])
            self.gaze = self.start
            return
        self.delta = _error(self.start, self.gaze)
        if self.plan.head is None:
            self.land = self.director.plan(self.delta, self.start, target)
        else:
            self.land = main_sequence(hypot(*self.delta))

    def _pursue(self, target, dt):
        if not self.tracker or not dt:
            return (0., 0.), ()
        angle = bearing(sub(target, self.reference))
        step = _error(angle, self.previous)
        self.previous = angle
        self.path = tuple(a+b for a, b in zip(self.path, step))
        pos = self.tracker.step(dt, self.path)
        return _error(self.path, pos), tuple(zip(angle, self.tracker.velocity))

    def _alignment(self, t, elevation, left, right):
        config = self.plan.strabismus
        if not config:
            return left, right, False
        exo = config.deviation(elevation)
        switches = self.plan._switches
        while self.switch_index+1 < len(switches) and switches[self.switch_index+1][0] <= t:
            self.switch_index += 1
            onset, self.eye = switches[self.switch_index]
            self.start_weight = self.weight
            self.until = onset + main_sequence(exo)
        active = t < self.until
        end = float(self.eye == 'right')
        if active:
            onset = switches[self.switch_index][0]
            u = ease((t-onset)/(self.until-onset))
            self.weight = self.start_weight + (end-self.start_weight)*u
        else:
            self.weight = end
        return left-self.weight*exo, right+(1-self.weight)*exo, active

    def step(self, t):
        p = self.plan
        dt = t-self.last
        self.last = t
        old = self.index
        while self.index+1 < len(p._cues) and p._cues[self.index+1].time <= t:
            self.index += 1
        cue = p._cues[self.index]
        moving = callable(cue.target)
        target = point(cue.target(t)) if moving else cue.target
        if old != self.index:
            self._select(target, moving)
            if moving and p.head is None:
                self.director.start_tracking(target)
        elapsed = t-cue.time
        lag, pursuit = self._pursue(target, dt if old == self.index else 0.)
        prev = self.head
        if dt:
            if p.head is not None:
                self.head = p.head(t)
            else:
                self.head = self.director.advance(elapsed, dt, pursuit, target, t)
        head = self.head
        relative = sub(target, head.center)
        goal = bearing(relative)
        done = ease(elapsed/self.land) if self.land else 1.
        if p.head is None and self.land and done < 1:
            done = self.director.recruit(self.delta, self.start, done)
        speed = (done-self.prior)/dt if dt else 0.
        self.prior = done
        self.gaze = tuple(x-(1-done)*d-e for x, d, e in zip(goal, self.delta, lag))
        demand = head.demands(target, p.ipd)[2]
        event = None
        burst = [0., 0.]
        if self.land and speed and hypot(*self.delta) > .01:
            event = 'shift'
            head_step = _error(bearing(head.local(target)), bearing(prev.local(target)))
            burst = [d*speed+h/dt for d, h in zip(self.delta, head_step)]
        if self.tracker and self.tracker.saccading:
            event = 'catch-up'
            burst = [a+b for a, b in zip(burst, self.tracker.saccade_velocity)]
        if dt:
            compensation = demand-prev.demands(target, p.ipd)[2]
            self.vergence.step(dt, demand, *burst, saccading=event is not None,
                               compensation=compensation)
        # Construct separate rays at the current range. Keeping the target fixed
        # in space automatically compensates yaw, pitch, roll and translation.
        aim = (target if done == 1 and not any(lag) else
               add(head.center, times(direction(*self.gaze), hypot(*relative))))
        # Invert the subtended horizontal angle along the current gaze ray.
        # Effective half-baseline d gives tan(V) = 2 d y / (x²+y²-d²).
        # Scaling this baseline instead of jumping to the new range avoids
        # instantaneous changes of monocular elevation in oblique depth steps.
        x, y, z = head.local(aim)
        v = radians(self.vergence.angle)
        if y > 1e-9 and abs(v) < 1.55:
            h = hypot(x, y)
            b = (y/h)*cos(v)
            d = h*sin(v)/(hypot(b, sin(v))+b)
            l, r = bearing((x+d, y, z)), bearing((x-d, y, z))
        else:
            l, r, _ = head.demands(aim, p.ipd)
        left, right, switching = self._alignment(t, (l[1]+r[1])*.5, l[0], r[0])
        if switching:
            event = 'switch'
        # Flag unreachable marks. Never silently turn an eyeball through the skull.
        limited = abs(left) > 48 or abs(right) > 48 or max(abs(l[1]), abs(r[1])) > 38
        if limited:
            left, right = (min(48., max(-48., x)) for x in (left, right))
        return Pose(t, head.center, head.rotation,
                    direction(left, min(38., max(-38., l[1]))),
                    direction(right, min(38., max(-38., r[1]))),
                    target, left-right, event, 'switching' if switching else self.eye, limited)
