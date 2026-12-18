"""One named cue for a flight, a landing, and a close pass. Run with Python 3.10+."""
from bisect import bisect_right
from math import pi, sin

from naturalgaze import Performance

# Metres, in the actor's neutral frame. Positive X is the actor's right.
FLOWER = (-.235, .415, -.089)
HOME = (0., .345, 0.)
LAND, LEAVE = 5.8, 8.3
DURATION = 17.
FLIGHT = (
    (0., HOME), (.36, HOME),
    (1.21, (-.115,.422,.093)), (1.93, (-.188,.502,.034)),
    (2.64, (-.082,.440,-.039)), (3.40, (.185,.404,.045)),
    (3.94, (.202,.447,.101)), (4.58, (.041,.514,.052)),
    (5.33, (-.209,.435,-.005)), (LAND, FLOWER), (LEAVE, FLOWER),
    (8.91, (-.163,.430,.076)), (9.47, (.115,.364,.050)),
    (10.07, (.151,.279,-.041)), (10.84, (.020,.194,-.030)),
    (11.46, (-.021,.166,.018)), (12.06, (-.026,.188,.038)),
    (12.94, (-.193,.391,.092)), (13.48, (-.132,.503,.031)),
    (14.34, (.102,.462,-.068)), (15.04, (.095,.427,.008)),
    (15.78, HOME), (DURATION, HOME),
)
_TIMES = tuple(t for t, _ in FLIGHT)


def _tangent(i):
    _, p = FLIGHT[i]
    if i == 0 or i == len(FLIGHT)-1 or p in (FLOWER, HOME):
        return (0.,)*3
    start, a = FLIGHT[i-1]
    end, b = FLIGHT[i+1]
    return tuple((y-x)/(end-start) for x,y in zip(a,b))


_TANGENTS = tuple(map(_tangent, range(len(FLIGHT))))


def bee(t):
    """Cubic Hermite flight with a small flutter that dies away at the flower."""
    if t <= 0 or t >= DURATION:
        return HOME
    i = bisect_right(_TIMES, t)-1
    start, a = FLIGHT[i]
    end, b = FLIGHT[i+1]
    if a == b:
        return a
    dt = end-start
    u = (t-start)/dt
    envelope = min(1., (t-.36)*4, (15.78-t)*4, abs(t-LAND)*4, abs(t-LEAVE)*4)
    flutter = .00032 * sin(envelope*pi/2)**2
    return tuple(x+(y-x)*u*u*(3-2*u) + dt*u*(1-u)*((1-u)*v-u*w)
                 + flutter*sin(t*f) for x,y,v,w,f in
                 zip(a,b,_TANGENTS[i],_TANGENTS[i+1],(22.,17.,28.)))


def performance(*, ipd=.064, settle=1.):
    kay = Performance({'bee': bee}, neck=(0., .066, .044), ipd=ipd,
                      follow=.57, settle=settle)
    kay.follow('bee')
    return kay


if __name__ == '__main__':
    kay = performance()
    poses = kay.sample(DURATION, fps=120)
    print(len(poses), 'poses, review findings', kay.review(poses))
