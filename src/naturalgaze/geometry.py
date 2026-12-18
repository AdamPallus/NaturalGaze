"""Metres, degrees and scalar-first quaternions. X right, Y ahead, Z up."""
from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, isfinite, radians, sin

Vec = tuple[float, float, float]
Quat = tuple[float, float, float, float]
Pair = tuple[float, float]
ORIGIN = (0., 0., 0.)
IDENTITY = (1., 0., 0., 0.)


def point(v) -> Vec:
    a = tuple(map(float, v))
    if len(a) != 3 or not all(map(isfinite, a)):
        raise ValueError("expected three finite XYZ coordinates")
    return a


def add(a, b):
    return a[0]+b[0], a[1]+b[1], a[2]+b[2]


def sub(a, b):
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def times(a, k):
    return a[0]*k, a[1]*k, a[2]*k


def normalize(v):
    n = hypot(*v)
    if not 1e-12 < n < float('inf'):
        raise ValueError("direction or rotation must be finite and nonzero")
    return tuple(x/n for x in v)


def lerp(a, b, t):
    return tuple(x + t*(y-x) for x, y in zip(a, b))


def interpolate_rotation(a, b, t):
    if sum(x*y for x, y in zip(a, b)) < 0:
        b = tuple(-x for x in b)
    return normalize(lerp(a, b, t))


def rotate(q: Quat, v: Vec) -> Vec:
    """Active rotation by unit quaternion q."""
    w, x, y, z = q
    a, b, c = v
    u, r, s = 2*(y*c-z*b), 2*(z*a-x*c), 2*(x*b-y*a)
    return a+w*u+y*s-z*r, b+w*r+z*u-x*s, c+w*s+x*r-y*u


def inverse(q: Quat) -> Quat:
    return q[0], -q[1], -q[2], -q[3]


def rotation(yaw=0., pitch=0., roll=0.) -> Quat:
    """Yaw right, pitch up, then roll right ear down about local forward."""
    a, b, c = radians(-yaw)/2, radians(pitch)/2, radians(roll)/2
    ca, sa, cb, sb, cc, sc = cos(a), sin(a), cos(b), sin(b), cos(c), sin(c)
    return (ca*cb*cc-sa*sb*sc, ca*sb*cc-sa*cb*sc,
            ca*cb*sc+sa*sb*cc, sa*cb*cc+ca*sb*sc)


def bearing(v: Vec) -> Pair:
    return degrees(atan2(v[0], v[1])), degrees(atan2(v[2], hypot(*v[:2])))


def direction(yaw: float, pitch: float = 0.) -> Vec:
    a, b = radians(yaw), radians(pitch)
    return sin(a)*cos(b), cos(a)*cos(b), sin(b)


def wrap(a):
    return (a+180.) % 360. - 180.


def ease(t):
    t = max(0., min(1., t))
    return t*t*t*(10 + t*(-15 + 6*t))


@dataclass(frozen=True)
class Head:
    """Absolute eye midpoint and skull orientation in the neutral reference frame."""
    center: Vec = ORIGIN
    rotation: Quat = IDENTITY

    def __post_init__(self):
        q = tuple(map(float, self.rotation))
        if len(q) != 4:
            raise ValueError("expected a quaternion in WXYZ order")
        object.__setattr__(self, 'center', point(self.center))
        object.__setattr__(self, 'rotation', normalize(q))

    @classmethod
    def angles(cls, yaw=0., pitch=0., roll=0., *, center=ORIGIN):
        return cls(center, rotation(yaw, pitch, roll))

    def local(self, target):
        return rotate(inverse(self.rotation), sub(target, self.center))

    def demands(self, target: Vec, ipd: float) -> tuple[Pair, Pair, float]:
        """Each eye has its own origin. Total horizontal vergence is L minus R."""
        x, y, z = self.local(target)
        if hypot(x, y, z) < 1e-8 or hypot(abs(x)-ipd/2, y, z) < 1e-8:
            raise ValueError("target coincides with the eye midpoint or an eye")
        left, right = bearing((x+ipd/2, y, z)), bearing((x-ipd/2, y, z))
        return left, right, wrap(left[0]-right[0])


@dataclass(frozen=True)
class Pose:
    time: float
    center: Vec
    head: Quat
    left: Vec
    right: Vec
    target: Vec
    vergence: float
    saccade: str | None
    fixating: str
    limited: bool

    def rays(self, ipd: float = .064):
        """Return (origin, direction) in world coordinates, anatomical left then right."""
        offset = rotate(self.head, (ipd/2, 0., 0.))
        return ((sub(self.center, offset), rotate(self.head, self.left)),
                (add(self.center, offset), rotate(self.head, self.right)))

    def errors(self, ipd: float = .064) -> Pair:
        """Errors to target in angular degrees, accurate even near zero."""
        def error(o, ray):
            a, b, c = normalize(sub(self.target, o))
            x, y, z = ray
            return degrees(atan2(hypot(b*z-c*y, c*x-a*z, a*y-b*x), a*x+b*y+c*z))
        l, r = self.rays(ipd)
        return error(*l), error(*r)
