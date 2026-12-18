# Directing attention

Use one `Performance` per character on the scene clock. Name each target once
and cue the changes of attention. A target is either a stationary point in
metres or a function of absolute seconds returning such a point. Calibrate
coordinates separately for each actor. The engine does not infer story intent
or find a face by parsing a name.

For a single moving object, register its path and call `actor.follow("bee")`.
This is shorthand for `actor.look_at("bee", at=0)`. For a later change,
use `actor.follow("bee", at=2.4)`. Both calls keep the same target through
pauses, changes of distance, and renewed motion. See the runnable
[flight example](../examples/bee.py). A fresh cue on each frame is unnecessary.

```python
from naturalgaze import Performance

def listener(t):
    move = min(1., max(0., (t-1.85)/.8))
    return (.33*move, .74+.06*move, .04*move)

actor = Performance({
    "page.first": (.084, .41, -.243),
    "page.next": (.035, .41, -.243),
    "listener.eyes": listener,
}, neck=(0, .066, .044))

actor.look_at("page.first", at=0)
actor.look_at("page.next", at=.52)
actor.look_at("listener.eyes", at=1.15)
actor.look_at("page.next", at=3.6)
poses = actor.sample(5, fps=120)
print(actor.attention(2.0), actor.review(poses))
```

The listener starts moving after the gaze shift. The same cue handles both.
Use pure callbacks because the solver may query the same time more than once.
The [JSON version](../examples/attention.json) uses keyed target positions.

## Camera cuts and performance

Cue time is motion onset on the scene timeline. Supply an established
fixation at zero, including when an actor first appears in a later shot.
Leave an existing cue running through a camera cut or a blink. Repeating
the same named cue keeps the current controller state. A change of viewing
eye uses `actor.switch(2.78, "left")` with a configured strabismus model.

For a cut, sample the scene once and slice the poses. Alternatively,
`actor.sample(5, fps=120, start=2)` evaluates the full history through time
5 and returns samples from 2 through 5 inclusive. Absolute pose times and
the frame grid stay unchanged. Avoid double-keying shared endpoints.
When baking, frame_start refers to scene time zero. For a file whose frame
1 represents scene time 2 s at 24 fps, use frame_start of −47.

## How the actor turns

With a stationary neck pivot, supply the neutral vector from the pivot to
the eyes. During acquisition, most of a small glance stays in the eyes.
On larger turns the first phase can leave about 10° on each axis at full
head recruitment. The solver accounts for the eye midpoint moving on an arc.
A vertical turn can start while the eyes are still acquiring the mark.
Temporary excursions remain possible. This range and the timing are artistic
choices. Keep marks in front of the actor and use body turns for large angles.

* Omit `initial` for an automatic opening pose. Specify `initial=(yaw,pitch)`
  in degrees to preserve a deliberate starting posture until a cue or motion.
* The constructor's `follow` controls how much head movement to recruit
  during acquisition and tracking. The method `actor.follow(name)` gives a cue.
* In 0.3, `settle=1` lets the head turn farther after about 420 ms of
  stillness. A damped turn brings the mean gaze direction toward straight
  ahead in the skull. The eyes counterrotate and retain convergence.
  `settle=.5` adds half the extra turn. `settle=0` keeps the original 0.2
  behavior, which may already be close to centered. This is a choice of
  acting style. Neither the timing nor a particular residual angle is an
  empirical requirement. The extra turn is independent of authored gestures.
* Use `follow=0` to keep the head still, either throughout the plan or on
  one cue. This also disables settling. A supplied `gesture(t)` can add yaw, pitch and roll to automatic
  motion. Use it for a small nod or tilt. It also runs during a fixation.
* Use `head=motion` on an existing performance or translating pivot. It
  supplies the eye midpoint and skull orientation. The solver preserves
  that take and computes eye rotations from it. Stage the head and body
  first if the posture would keep the eyes far from center.
* Use the lower-level `Gaze` class to reproduce the original 0.1 motion
  studies. It takes explicit `look` and `track` cues and retains the old
  head response. Both interfaces share the binocular solver.

Moving marks use the existing smooth pursuit and catch-up generator. In
`Performance`, head velocity responds separately to target speed and position
relative to the head. This permits the head to turn faster than the target
and the eyes to return toward center. Initial eye position affects onset and
gain. The horizontal ramp behavior draws on
[Pallus & Freedman (2016)](https://pmc.ncbi.nlm.nih.gov/articles/PMC5058444/).
The 220 ms baseline delay, filtering, pause handling, vertical extension
and posture settings are animation approximations. No raw data were fit.

## Review

Run `actor.review(poses)` at 120–480 Hz. Each finding records a kind, target,
absolute start and end seconds, and peak angle in degrees. Unknown targets
and missing opening attention are input errors. A `limited` finding records
a hard eye limit with peak angular error. Review the corresponding head and
body pose. `sustained_yaw` and `sustained_pitch` flag either eye beyond 18°
or 15° for at least 200 ms on one target. Use `yaw`, `pitch` and `seconds`
to change these review thresholds, particularly for intentional misalignment.

A `miss` is a sightline error greater than `tolerance` (default 0.5°) after a
mark has been stationary for 550 ms in the samples. During strabismus
only the viewing eye is checked for misses. The check skips saccades and
fixation switches. Review tracking error separately during pursuit.
Check the actual baked rig too, especially near a cut or a fast motion.
