# Using NaturalGaze in an animation pipeline

Start with [a runnable example](README.md). Choose a workflow from the shot.
Use the [JSON interface](docs/cli.md) for non-Python hosts.

## Direct a scene

Use [Performance](docs/directing.md) or [named JSON cues](examples/attention.json)
for new work. Give each actor an initial fixation and one cue per change.
Sample the same timeline through cuts. Capture any moving marks in the
viewer’s coordinates before baking. Keep authored head motion on translating
pivots. Review the reported intervals and check the baked sightlines.
To track one object, register its position function and call
`actor.follow("bee")` once. See [the landing example](examples/bee.py).
Set `settle` on the character for the extent of recentering on long holds.
Keep it at 0 when reproducing an existing 0.2 performance.

## Preserve an existing performance

1. Identify the intended world target, eye pivots, optical axes and head.
   Measure interocular distance (`ipd`) in metres. Keep anatomical left
   and right consistent even when the camera faces the actor.
2. Extract the evaluated eye midpoint and absolute head rotation, including
   parent motion. Convert to the neutral frame (+X right, +Y ahead, +Z up).
   Supply `Gaze(ipd=ipd, head=lambda t: Head(center(t), rotation(t)))`.
3. Call `look(0, mark)` for an initial hold. Add `look(t, point)` for each
   intentional shift. For continuous motion use `track(t, path)` where
   `path` receives absolute shot seconds. A new look each frame restarts
   the shift. Apply the two head-local rays once. They already compensate
   for the moving skull.

### Blender objects and pose bones

Use a working copy. Inside Blender, put the absolute package `src` directory
on `sys.path`. At a neutral frame, choose one binding and substitute the rig's
actual names.

```python
import bpy
from naturalgaze.blender import bind

objects = bpy.data.objects
rig = bind(objects["Head"], objects["Eye.L"], objects["Eye.R"])

# For a bone rig, use these lines instead.
# bones = objects["Armature"].pose.bones
# rig = bind(bones["head"], bones["eye.L"], bones["eye.R"])
```

Use `rig.point(world_xyz)` for target coordinates. Capture the head with
`rig.motion(seconds, frame_start=start)` before editing. Use that callback
as `head` and `rig.ipd` as the spacing. Bake with
`rig.bake(poses, frame_start=start, eyes_only=True)`. Output controls must
accept direct rotations and have no existing rotation curves. See the
[Blender guide](docs/blender.md) for optical axes, subframes and constraints.

## Generate a new take

Use `Performance(marks, ipd=rig.ipd, neck=rig.neck)` for a fixed Blender head pivot
and bake with `eyes_only=False`. Elsewhere supply the neutral vector from
pivot to eye midpoint as `neck`. Set `follow` from 0 to 1 to control head
recruitment. Configure strabismus or fixation switches only when requested.

## Verify before delivery

- Inspect `limited` and `pose.errors(ipd)`. Check settled holds against
  the intended mark, including during continued head motion. In Blender
  also check `rig.at(t, frame_start=start).errors(mark)` after baking.
  Allow for pursuit lag, depth changes and intentionally deviated eyes.
- Review the entire shot at normal speed from the shot camera. Inspect
  saccades and transitions at higher sampling rates if needed.
- From the package root run the relevant checks.

```sh
PYTHONPATH=src python -m unittest discover -s tests
blender --background --factory-startup --python-exit-code 1 --python tests/blender_check.py
```
