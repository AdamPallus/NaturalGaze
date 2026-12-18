# Baking gaze in Blender

Run inside Blender's Python on a working copy. For a source checkout, add
the absolute path to `NaturalGaze/src` to `sys.path` before importing. No
add-on, installer or third-party Python modules are needed.

## Name objects and points on moving rigs

Calibrate the viewer once at a neutral frame as below. Supply objects,
pose bones or pairs of a joint and a local XYZ offset in Blender units.
Capture the targets before changing the scene. All points are sampled
in one pass and converted to this viewer’s coordinates. The current frame
is restored. The captured functions interpolate and hold their endpoints.

For an animated bee with its origin in the thorax, use the binding below
and capture the whole flight once. Changing the flight just requires a new
capture and bake.

```python
from naturalgaze import Performance

marks = rig.targets({"bee": objects["Bee"]}, duration=17, frame_start=1, sample_rate=120)
kay = Performance(marks, ipd=rig.ipd, neck=rig.neck, follow=.57, settle=1.)
kay.follow("bee")
poses = kay.sample(17, fps=120)
print(kay.review(poses))
rig.bake(poses, frame_start=1)
```

For a sequence of marks, use one cue per change of attention.

```python
from naturalgaze import Performance

marks = rig.targets({
    "page.word": (objects["Letter"], (.03, 0, .01)),
    "listener.eyes": objects["Eye midpoint"],
    "hand": objects["Listener"].pose.bones["hand.L"],
}, duration=5, frame_start=1, sample_rate=120)
actor = Performance(marks, ipd=rig.ipd, neck=rig.neck)
actor.look_at("page.word", at=0).look_at("listener.eyes", at=1.15)
actor.look_at("hand", at=3.2)
poses = actor.sample(5, fps=120)
print(actor.review(poses))
rig.bake(poses, frame_start=1)
```

For an already animated head, replace `neck=rig.neck` with
`head=rig.motion(5, frame_start=1, sample_rate=120)` and bake with
`eyes_only=True`. On a moving body or mount use this second workflow. For
mutual eye contact, stage both head performances before capturing their
eye midpoints. A captured path is a snapshot. Recapture after edits.

## Stabilize eyes on an existing take

Choose a calibration frame where the eyes face straight ahead in the head.
Use the character's anatomical left and right. Each eye joint must pivot
at the center of its eyeball. For pose bones, supply `arm.pose.bones[name]`,
not edit bones. Replace the example object names and frames below.

```python
import bpy
from naturalgaze import Gaze
from naturalgaze.blender import bind

scene = bpy.context.scene
objects = bpy.data.objects
scene.frame_set(1)
rig = bind(objects["Head"], objects["Eye.L"], objects["Eye.R"])
target = rig.point(objects["Mark"].matrix_world.translation)
fps = scene.render.fps / scene.render.fps_base
start = 1
seconds = 2.0

# Capture the animated head before changing either eye.
motion = rig.motion(seconds, frame_start=start, sample_rate=4 * fps)
gaze = Gaze(ipd=rig.ipd, head=motion).look(0, target)
poses = gaze.sample(duration=seconds, fps=2 * fps)
rig.bake(poses, frame_start=start, eyes_only=True)

# Measure evaluated sight lines, including the actual parent transforms.
errors = [rig.at(i / fps, frame_start=start).errors(target)
          for i in range(int(seconds * fps) + 1)]
print("Worst error in degrees", max(map(max, errors)))
```

The mark in this example remains stationary. Small errors are expected
during interpolation. Check larger ones for swapped eyes, incorrect axes,
a facial constraint or a mark outside the comfortable eye range. For
alternating fixation, check the fixating eye. During shifts and pursuit,
compare the evaluated rays to the sampled animation.

When capture and bake rates differ, the sampled head can differ slightly
from the evaluated frame. For engine `Pose` objects in eyes-only mode,
the adapter rotates each eye's ray by the change in direction to the mark
from its actual socket. This preserves that eye's angular error, including
intentional deviation during a fixation switch. With matching geometry
the correction is the identity. Inspect intermediate frames as well as
the keys when a shot has fast head motion or close targets.

## Generate head motion too

On a fresh neutral calibration with a stationary head pivot, use the
measured vector from that pivot to the eye midpoint. Targets are canonical
metres from the midpoint in the bind pose. `rig.point(world_xyz)` converts
Blender world coordinates using the scene's unit scale.

```python
gaze = Gaze(ipd=rig.ipd, neck=rig.neck)
gaze.look(0, (0, 2, 0)).look(0.75, (1.0, 1.35, -0.1))
rig.bake(gaze.sample(duration=2, fps=2 * fps))
```

A moving parent can rotate the head joint. The adapter compensates for
its rotation. If the pivot itself translates during a shot, use the
existing-take workflow to capture the actual socket positions. The
adapter never keys translations or changes the length of a neck.

## Calibration and time

- `bind(head, left, right, *, forward=None, up=(0, 0, 1), eye_axis=None)`
  uses the eye baseline and world up to infer the anatomical frame.
  For a pitched neutral pose, pass explicit world `forward` and `up`.
- By default each eye's current orientation means straight ahead. For
  converged or misaligned bind poses, pass a local optical axis such as
  `eye_axis=(0, -1, 0)` or an anatomical left/right pair such as
  `eye_axis=((1, 0, 0), (0, 0, -1))`. The adapter aims each eye by the
  shortest rotation from straight ahead.
- `rig.sample()` reads the evaluated frame. `rig.at(t, frame_start=1)`
  reads seconds into a take and restores the frame. Both return
  `center`, `head` in WXYZ order, `ipd`, and head-local `left` and `right`
  unit rays. `errors(point)` returns two angular errors in degrees.
- `rig.motion(duration, frame_start=1, sample_rate=None)` samples twice
  per scene frame by default. It returns an interpolating head callback
  clamped to the sampled interval. Increase the rate for fast rotations.
- The optional `fps` on `at`, `motion` and `bake` converts seconds to scene
  frames. Leave it at its scene default even when sampling gaze faster
  for motion blur. Key time is `frame_start + pose.time * fps`.
  `rig.bake` returns these frame numbers. The one-call convenience
  `bake(poses, head, left, right, **options)` returns the calibration.

## Supported rigs and writes

Use ordinary rigid parenting with rotation inheritance. For head animation
both eyes must descend from the head. Avoid shear, negative scale, animated
scale, changing interocular distance and independent eye translations.
The output controls must accept direct rotation. For complex rigs, bake on
a clean control layer or duplicate rig and transfer the result.

The adapter switches written joints to quaternion mode and inserts linear
keys. It rejects existing rotation keys, drivers, active constraints, delta
rotations, shared actions and active NLA on the outputs. Other channels on
the same armature can remain animated. Use a fresh copy for another bake.
With `eyes_only=True`, head keys, constraints and rotation mode stay intact.
The adapter restores the current frame and never saves a file.

Run the synthetic object, pose-bone and fixation checks from the package root
with `blender --background --factory-startup --python-exit-code 1 --python tests/blender_check.py`.
