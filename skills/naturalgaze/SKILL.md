---
name: naturalgaze
description: Animate a 3D character's eyes and head in Blender, Python or a JSON pipeline. Use for drifting eyes during head turns, eye contact in dialogue, look-at targets, coordinated gaze shifts and saccades, head-free pursuit, near/far vergence or directed strabismus. Applies to animation, not webcam tracking.
license: MIT
---

# NaturalGaze

Work from the intended point of attention and the actual rig. Preserve authored animation unless the shot calls for a new performance.

## Get the solver

Use the [NaturalGaze repository](https://github.com/AdamPallus/NaturalGaze) or its [v0.3.0 release](https://github.com/AdamPallus/NaturalGaze/releases/tag/v0.3.0). Import `naturalgaze` from the wheel or put the repository's `src` on the Python path. The core runs on Python 3.10+ without dependencies. For a non-Python host, pipe one scene into `python -m naturalgaze -` using the [JSON schema](https://github.com/AdamPallus/NaturalGaze/blob/v0.3.0/docs/cli.md).

## Identify the shot

* Existing acting, translating body or moving mount. Sample the absolute skull quaternion and eye midpoint, including parents. Supply `head(t)` returning `Head(center, rotation)`. Apply only the eye directions.
* New head turns on a fixed pivot. Supply `neck`, the neutral vector from pivot to eye midpoint. Apply both head and eye motion.
* In Blender, follow the [binding guide](https://github.com/AdamPallus/NaturalGaze/blob/v0.3.0/docs/blender.md). Capture the original head via `rig.motion` and moving marks via `rig.targets` before baking onto a working copy. Use `eyes_only=True` when preserving a take.

## Direct attention

In the neutral frame the origin is the eye midpoint, +X is anatomical right, +Y forward and +Z up. Use metres, degrees and absolute seconds. Measure `ipd` between eye pivots.

```python
from naturalgaze import Performance

actor = Performance({"listener": (0, 1.2, 0), "hand": lambda t: (.1*t, .6, -.1)},
                    neck=(0, .066, .044))
actor.follow("listener").follow("hand", at=1.2)
poses = actor.sample(3, fps=120)
print(actor.review(poses))
```

Start at zero. Give one cue per change of attention. A moving mark is a function of scene time. Reissuing a new target every frame destroys the continuous pursuit history. Keep the timeline across cuts. Set `settle` to vary recentering after a stop. Enable misalignment or alternate fixation only for a character who calls for it.

## Check the bake

`pose.head` is absolute WXYZ. `pose.left` and `pose.right` are anatomical, head-local unit rays and already include compensation. Avoid double rotation. Inspect `limited` and settled sightline errors on the actual rig. Allow brief lag, catch-up saccades and changes in convergence. In strabismus, assess only the viewing eye. Watch the shot at playback speed.
