"""Automatic posture for directed performances. All gains are animation choices."""
from math import atan2, copysign, degrees, exp, hypot, sqrt, tanh

from .geometry import Head, add, bearing, point, rotate, rotation, sub, wrap
from .head import Director


def resting(target, neck):
    """Find a relaxed pose, accounting for motion of the sockets on the neck arc."""
    center = (0., 0., 0.)
    for _ in range(5):
        goal = bearing(sub(target, center))
        # Ease toward a small residual eye angle. A glance close to the
        # midline can stay almost entirely in the eyes.
        angles = tuple(v - 10.*tanh(v/10.) for v in goal)
        center = sub(rotate(rotation(*angles), neck), neck)
    return angles


def _centered(target, neck):
    """Rotate about the pivot so the target lies straight ahead of the eye midpoint."""
    # Solve target + neck = rotation(yaw,pitch) * (nx, ny + distance, nz).
    # Merely using bearing(target) misses near marks as the sockets translate.
    x, y, z = add(target, neck)
    nx, ny, nz = neck
    horizontal = sqrt(max(0., x*x+y*y-nx*nx))
    forward = sqrt(max(0., horizontal*horizontal+z*z-nz*nz))
    if not horizontal or forward <= ny:
        return resting(target, neck)
    return (degrees(atan2(x,y)-atan2(nx,horizontal)),
            degrees(atan2(z,horizontal)-atan2(nz,forward)))


class _Axis:
    """Pursuit of one angular component. Preserve the initial posture until onset."""
    def __init__(self, target, angle):
        self.last = target
        self.hold = self.angle = angle
        self.speed = self.quiet = 0.
        self.elapsed = None

    def advance(self, dt, target):
        velocity = wrap(target-self.last)/dt
        moving = abs(velocity) > .01
        if moving and (self.elapsed is None or self.quiet >= .3):
            self.offset = wrap(self.last-self.angle)*copysign(1., velocity)
            self.delay = .220 - .00125*max(-18., min(18., self.offset))
            self.elapsed = 0.
        self.quiet = 0. if moving else self.quiet+dt
        self.last = target
        if self.elapsed is None:
            return self.angle
        self.elapsed += dt
        age = self.elapsed-self.delay
        if age < 0.:
            # Finish braking from the last pass during new recruitment latency.
            target, velocity, moving = self.hold, 0., False
        else:
            self.hold = target
        gain = 1.-(.34-.20*tanh(self.offset/9.))*exp(-max(0., age-.22)/.14)
        demand = gain*velocity + (4.35 if moving else 5.8)*wrap(target-self.angle)
        if moving and demand*velocity < .18*velocity**2 and age < .45:
            demand = .18*velocity
        tau = .115 if moving else .070
        self.speed += (1.-exp(-dt/tau))*(max(-240., min(240., demand))-self.speed)
        self.angle += dt*self.speed
        return self.angle


class RelaxedDirector(Director):
    def __init__(self, initial, neck, follow, gesture, settle, auto):
        super().__init__(initial, neck, follow)
        self.gesture = gesture
        self.time = 0.
        self.settle = settle
        self.can_settle = auto
        self._reset_hold()

    def _reset_hold(self):
        self.still = 0.
        self.last_target = None
        self.retained = [0., 0.]
        self.previous = self.axes
        self.bias = [0., 0.]
        self.bias_speed = [0., 0.]

    def plan(self, delta, goal, target):
        # The next turn inherits the adjusted position and speed.
        self._reset_hold()
        self.can_settle = True
        return super().plan(delta, goal, target)

    def advance(self, elapsed, dt, pursuit, target, time):
        if self.settle and elapsed < dt and any(self.momentum):
            # Coast up to an interrupting cue, including the fraction of the
            # integration step before its onset. Keep the planned endpoint.
            drift = tuple(v*(dt-elapsed) for v in self.momentum)
            self.origin = tuple(a+b for a,b in zip(self.origin, drift))
            self.travel = tuple(a-b for a,b in zip(self.travel, drift))
        return super().advance(elapsed, dt, pursuit, target, time)

    def posture(self, current, dt, target):
        if not self.settle or not self.follow:
            return current
        moved = self.last_target is not None and hypot(*sub(target, self.last_target)) > dt*.0001
        self.last_target = target
        if moved:
            if self.still > .42:
                self.retained[:] = self.bias
            self.still = 0.
            self.can_settle = True
        else:
            self.still += dt
        # Give pursuit time to brake. Respect a deliberate opening pose up to
        # the first motion. Let a small extra turn develop only on a long hold.
        resting_now = self.can_settle and self.still > .42
        previous, self.previous = self.previous, current
        if resting_now:
            goal = _centered(target, self.neck)
        elif not any(self.bias):
            return current
        # Critically damped correction. Release in proportion to the actual
        # turn, so a moving target cannot pre-empt the head's response latency
        # or undo the other axis's settled pose during single-axis pursuit.
        rate = 7.5 if resting_now else 14.
        decay = exp(-rate*dt)
        for i, angle in enumerate(current):
            self.retained[i] *= exp(-abs(angle-previous[i])/6.)
            want = self.settle*wrap(goal[i]-angle) if resting_now else self.retained[i]
            error = self.bias[i]-want
            slope = self.bias_speed[i]+rate*error
            self.bias[i] = want+(error+dt*slope)*decay
            self.bias_speed[i] = (self.bias_speed[i]-dt*rate*slope)*decay
        return tuple(a+b for a,b in zip(current, self.bias))

    def pose(self):
        if not self.gesture:
            return super().pose()
        yaw, pitch, roll = point(self.gesture(self.time))
        q = rotation(self.axes[0]+yaw, self.axes[1]+pitch, roll)
        return Head(sub(rotate(q, self.neck), self.neck), q)

    def destination(self, relative, target):
        goal = resting(target, self.neck)
        travel = tuple(wrap(x-y) for x,y in zip(goal, self.axes))
        # Stay still through small changes on the page if the eyes have room.
        return tuple(self.follow*d if abs(d) > 1.5 or abs(r) > 12. else 0.
                     for d,r in zip(travel, relative))

    def early(self, delta, relative, vertical):
        normal = super().early(delta, relative, vertical)
        # Recruit pitch during a large glance. This is a desired head share,
        # never a clamp on either eye. Intentional eyes-only glances still work.
        if vertical and delta*relative > 0:
            return max(normal, min(abs(delta), abs(relative)-16.))
        return normal

    def start_tracking(self, target):
        self.baseline = tuple(o+d for o,d in zip(self.origin, self.travel))
        self.motion = [_Axis(a,b) for a,b in zip(bearing(target), self.baseline)]

    def track(self, dt, pursuit, target):
        if self.follow:
            # Track the actual mark independently of the smooth-gaze speed cap.
            # Add displacement to the end of the planned turn only once.
            for i,a in enumerate(bearing(target)):
                angle = self.motion[i].advance(dt,a)
                self.track_offset[i] = self.follow*(angle-self.baseline[i])
