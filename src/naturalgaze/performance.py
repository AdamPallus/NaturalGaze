"""Named cues on a continuous timeline for one actor."""
from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType

from .geometry import ORIGIN, Vec, bearing, point
from .posture import RelaxedDirector, resting
from .solver import Gaze, _time


@dataclass(frozen=True)
class Finding:
    kind: str
    target: str
    start: float
    end: float
    peak_deg: float


class Performance:
    """Direct one actor in their calibrated coordinate frame.

    A mark can be a stationary point or a pure function of absolute seconds.
    Initial head posture is relaxed unless explicitly posed or supplied.
    A gesture returns additive yaw, pitch and roll in degrees on a fixed pivot.
    """

    def __init__(self, targets: Mapping[str, Vec | Callable[[float], Vec]], *,
                 ipd=.064, neck=ORIGIN, initial=None, follow=1., head=None,
                 gesture=None, strabismus=None, settle=1.):
        if not isinstance(targets, Mapping) or not targets:
            raise ValueError('targets must be a nonempty mapping')
        if gesture is not None and (head is not None or not callable(gesture)):
            raise ValueError('gesture must be a callable on a generated head')
        if not 0 <= settle <= 1:
            raise ValueError('settle must be between 0 and 1')
        self.settle = settle
        marks = {}
        for name, mark in targets.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError('each target needs a nonempty name')
            marks[name] = mark if callable(mark) else point(mark)
        self.targets = MappingProxyType(marks)
        self._plan = Gaze(ipd=ipd, head=head, initial=(0.,0.) if initial is None else initial,
                          neck=neck, follow=follow, strabismus=strabismus)
        self.ipd = self._plan.ipd
        self._auto = initial is None and head is None
        self._gesture = gesture
        self._times = []
        self._names = []

    def follow(self, name: str, *, at: float = 0.) -> Performance:
        """Keep attending to a named mark from scene time zero or a later cue."""
        return self.look_at(name, at=at)

    def look_at(self, name: str, *, at: float, follow=None) -> Performance:
        """Hold or follow a mark until the next cue. An unchanged cue is a no-op."""
        if not isinstance(name, str) or name not in self.targets:
            raise ValueError(f'unknown target {name!r}')
        if self._times and _time(at) <= self._times[-1]:
            raise ValueError('cue times must increase strictly')
        if not self._times and at != 0:
            raise ValueError('initial attention must be defined at time 0')
        mark = self.targets[name]
        if self._names and self._names[-1] == name:
            if follow is not None and follow != self._plan._cues[-1].follow:
                raise ValueError('a repeated cue cannot change head contribution')
        else:
            apply = self._plan.track if callable(mark) else self._plan.look
            apply(at, mark, follow=follow)
        self._times.append(at)
        self._names.append(name)
        return self

    def switch(self, time: float, eye: str) -> Performance:
        self._plan.switch(time, eye)
        return self

    def attention(self, time: float) -> str:
        i = bisect_right(self._times, _time(time))-1
        if i < 0:
            raise ValueError('initial attention must be defined at time 0')
        return self._names[i]

    def _director(self):
        plan = self._plan
        initial = plan.initial
        if self._auto:
            first = plan._cues[0]
            v = first.target
            mark = point(v(0.)) if callable(v) else v
            initial = tuple(first.follow*a for a in resting(mark, plan.neck))
        return RelaxedDirector(initial, plan.neck, plan.follow, self._gesture,
                               self.settle, self._auto)

    def sample(self, duration, fps=60., *, start=0.):
        """Return original timeline samples in [start, duration], including motion history."""
        if not self._times:
            raise ValueError('initial attention must be defined at time 0')
        if _time(start) > duration:
            raise ValueError('start cannot exceed timeline end')
        poses = self._plan._sample(duration, fps, self._director())
        return poses if start == 0 else [p for p in poses if p.time >= start-1e-12]

    def review(self, poses, *, yaw=18., pitch=15., seconds=.2, tolerance=.5):
        """Report ranges to inspect. Thresholds describe a shot style, not physiology.

        Check misses only during established stationary holds and only in the
        viewing eye(s). A moving subject can have genuine lag and catch-ups.
        """
        if not all(isfinite(x) and x>=0 for x in (yaw,pitch,seconds,tolerance)):
            raise ValueError('review thresholds must be finite and nonnegative')
        findings, active = [], {}
        last = -1.
        previous = None
        stationary = 0.

        def finish(kind):
            name, t0, t1, peak = active.pop(kind)
            if not kind.startswith('sustained') or t1-t0 >= seconds-1e-10:
                findings.append(Finding(kind,name,t0,t1,peak))

        for p in poses:
            if p.time <= last:
                raise ValueError('review needs samples in increasing time order')
            last = p.time
            name = self.attention(p.time)
            if previous != (name,p.target):
                stationary = p.time
                previous = name,p.target
            angles = [bearing(v) for v in (p.left,p.right)]
            alerts = {}
            for i,(kind,bound) in enumerate((('sustained_yaw',yaw),('sustained_pitch',pitch))):
                value = max(abs(a[i]) for a in angles)
                if value > bound:
                    alerts[kind] = value
            if p.limited:
                alerts['limited'] = max(p.errors(self.ipd))
            elif p.time-stationary >= .55 and not p.saccade and p.fixating != 'switching':
                miss = max(e for side,e in zip(('left','right'),p.errors(self.ipd))
                           if p.fixating in (side,'both'))
                if miss > tolerance:
                    alerts['miss'] = miss
            for kind in list(active):
                if kind not in alerts or active[kind][0] != name:
                    finish(kind)
            for kind,value in alerts.items():
                span = active.setdefault(kind,[name,p.time,p.time,value])
                span[2], span[3] = p.time,max(value,span[3])
        for kind in list(active):
            finish(kind)
        return sorted(findings,key=lambda item:item.start)
