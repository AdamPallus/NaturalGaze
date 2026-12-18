"""Coordinated turns and tracking in the neutral body frame. See docs/models.md."""
from __future__ import annotations

from math import copysign, exp, hypot, tanh

from .geometry import Head, Pair, rotate, rotation, sub, wrap


def main_sequence(amplitude):
    return .023 + .0027*abs(amplitude)


def curve(t):
    # Integral of a beta(3, 4) velocity pulse with peak at 40% of the turn.
    u = min(1., max(0., t))
    return u**3 * (20 + u*(-45 + u*(36 - 10*u)))


def when(fraction):
    a, b = 0., 1.
    for _ in range(24):
        m = (a+b)*.5
        if curve(m) < fraction:
            a = m
        else:
            b = m
    return (a+b)*.5


def contribution(step, initial, vertical=False):
    """During acquisition only. Horizontal amplitude bends toward a 35° eye step."""
    a = abs(step)
    p = copysign(1., step)*initial
    threshold = max(0., (24. if vertical else 20.) - .60*p)
    excess = max(0., a-threshold)
    split = (.72 if vertical else .51) - .009*p
    ocular = threshold + 15*tanh(max(.14, min(.95, split))*excess/15)
    stop = 26. if vertical else 34.
    return max(0., a-ocular, min(a, a+p-stop))


def axis_travel(goal, vertical=False):
    # Little recruitment for brief foveal glances. Keep a comfortable eccentricity.
    return goal - (12. if vertical else 9.)*tanh(goal/(13. if vertical else 9.))


class Director:
    def __init__(self, initial: Pair, neck, follow):
        self.axes = tuple(initial)
        self.neck = neck
        self.follow = follow
        self.velocity = (0., 0.)
        self.track_velocity = [0., 0.]
        self.track_offset = [0., 0.]
        self.origin = self.axes
        self.travel = (0., 0.)
        self.duration = 0.
        self.delay = 0.
        self.momentum = (0., 0.)

    def pose(self):
        q = rotation(*self.axes)
        return Head(sub(rotate(q, self.neck), self.neck), q)

    def destination(self, relative, target):
        return tuple(self.follow*axis_travel(x, i) for i, x in enumerate(relative))

    def early(self, delta, relative, vertical):
        return contribution(delta, relative-delta, vertical)

    def start_tracking(self, target):
        """The legacy controller starts from the current gaze velocity."""

    def plan(self, delta: Pair, goal: Pair, target):
        step = hypot(*delta)
        relative = (wrap(goal[0]-self.axes[0]), goal[1]-self.axes[1])
        self.origin = self.axes
        self.momentum = self.velocity
        self.track_offset[:] = [0., 0.]
        self.track_velocity[:] = [0., 0.]
        self.travel = self.destination(relative, target)
        # Avoid spontaneous head recentering when the director changes only depth.
        if step < .2:
            self.travel = (0., 0.)
        total = hypot(*self.travel)
        if total < .01:
            self.duration = .16
            self.delay = 0.
            return main_sequence(step)
        share = 0.
        for i, (d, h) in enumerate(zip(delta, self.travel)):
            if d*h > 0 and abs(h) > .1:
                amount = self.early(d, relative[i], i)
                share = max(share, self.follow*amount/abs(h)*min(1., abs(d)/4))
        share = min(.92, share)
        self.duration = .235 + .0036*total
        land = max(main_sequence(step)+.0015*share*total, self.duration*when(share))
        self.delay = max(0., land-self.duration*when(share)) if share else land
        return land

    def recruit(self, delta, goal, progress):
        """Blend the late phase of large shifts into the moving orbital range."""
        for i, (d, h) in enumerate(zip(delta, self.travel)):
            if abs(d) > 25 and d*h > 0:
                # Keep a soft 4° knee below the peak excursion. Apply only
                # when the planned HEAD can actually deliver the required share.
                sign = copysign(1., d)
                bound = 31. if i else 40.
                at_rest = sign*wrap(goal[i]-self.origin[i]-h)
                if at_rest > bound-5:
                    continue
                relative = sign*wrap(goal[i]-self.axes[i])
                room = bound-relative+abs(d)*(1-progress)
                if room < 4.:
                    correction = min(0., room)-max(0., 1-abs(room)/4)**2
                    progress = max(0., progress+correction/abs(d))
        return progress

    def advance(self, elapsed, dt, pursuit, target, time):
        self.time = time
        u = curve((elapsed-self.delay)/self.duration) if self.duration else 0.
        # Preserve velocity at an interrupted cue, tapering it to zero in 100 ms.
        v = min(1., elapsed/.10)
        base = tuple(o + d*u + speed*.10*v*(1-v)**3 for o, d, speed in
                     zip(self.origin, self.travel, self.momentum))
        if pursuit:
            self.track(dt, pursuit, target)
        current = self.posture(tuple(a+b for a, b in zip(base, self.track_offset)), dt, target)
        self.velocity = tuple((x-y)/dt for x, y in zip(current, self.axes))
        self.axes = current
        return self.pose()

    def posture(self, current, dt, target):
        return current

    def track(self, dt, pursuit, target):
        # Head speed depends on the target in head coordinates as well as
        # its motion. Gaze velocity is never partitioned by a fixed ratio.
        for i, (angle, speed) in enumerate(pursuit):
            rel = wrap(angle - self.axes[i])
            recruit = .48 if i else .68
            demand = self.follow*(recruit*speed + 3.8*axis_travel(rel, i))
            self.track_velocity[i] += (1-exp(-dt/.085)) * (
                max(-170., min(170., demand)) - self.track_velocity[i])
            self.track_offset[i] += dt*self.track_velocity[i]
