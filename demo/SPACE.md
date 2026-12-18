# 3D targets and catch-up saccades

The second cut runs for 74.9 seconds at 60 fps. It uses the same low-level
solver as the first cut. All the original marks and movements are preserved.

The portrait faces the camera. The second camera looks down **from behind**
the character, so the two views reverse screen left and right. The gold sphere
is the world target. Teal is the character’s left eye and violet is the right.
The perspective view uses a stationary camera through each study and matches
the lens across related trials. Empty circles mark alternative target positions.
The grid is at neutral eye height. A short dotted vertical line shows elevation.

Each sightline starts at its own moving eye center. For most shots the colored
endpoint is the ray's intersection with a sphere at the target's current range,
measured from the midpoint of the eye centers. Misalignment and pursuit lag can
leave it visibly away from the mark. Dotted red rays in the VOR comparison
show the control with eyes held fixed relative to the skull. For the two
depth changes and their replay, the white ring marks the actual forward
intersection of the two rays. The solver does not assume that both eyes
are foveating the target in the strabismus shots. No shared fixation point
is inferred during those shots.

## Where to watch

| Film time | Movement |
| --- | --- |
| 0.00 s | Head turn, tilt and nod with the target at the camera |
| 4.65 s | The identical movement with and without compensation |
| 9.30 s | Fixed-head saccades |
| 13.20 s | Three 30° gaze shifts from different orbital starting positions |
| 19.80 s | Original pursuit |
| 26.45 s | Same path at twice the speed |
| 31.00 s | A return pass at 84°/s with two corrections during steady motion |
| 35.25 s | The two corrections at one eighth speed |
| 38.25 s | Head-fixed slow and fast vergence, then matched slow replay |
| 51.65 s | Exotropia and esotropia with a stationary target |
| 59.55 s | A and V patterns |
| 68.75 s | A reader with A-pattern exotropia transfers fixation while looking at the same person |

## Measuring the fast movements

[spatial.py](spatial.py) replays the original pursuit controller at 480 Hz
and separately integrates its signed corrective velocity. This removes
ongoing smooth movement from the amplitude. Event times must agree with
the character's simultaneous eye and head solve. The nominal duration is
the model's 23 ms + 2.7 ms/degree. The sampled pulse boundaries are
quantized to the simulation step.

| Target speeds in degrees/s | Pulses | Corrective amplitudes | Samples per pulse at 60 fps |
| --- | ---: | ---: | ---: |
| 24, 28, 19.625 | 6 | 1.95–3.35° | 1–2 |
| 48, 56, 39.25 | 6 | 5.00–8.24° | 2–3 |
| 48, 84, 39.25 | 8 | 4.52–14.53° | 2–4 |

The pursuit target trace and speed labels use the fixed center of the target
arc. The translating eye midpoint can have a slightly different instantaneous
angular velocity to the mark.

All six in the first and second trials follow starts or stops. At 84°/s,
the target can outrun the model's smooth tracking ceiling of 55°/s. Two
additional corrections of 4.52° and 4.59° occur while target velocity is
constant. The replay is the very same sequence of poses, one 480 Hz sample
per 60 fps frame. No extra saccades are inserted. These are animation
results, not measurements of human perception.

## Rebuilding

Use the same optional dependencies as the [first cut](README.md).
Run from the package root.

```sh
PYTHONPATH=src python demo/check_space.py
PYTHONPATH=src python demo/space_film.py --proof
PYTHONPATH=src python demo/space_film.py
python demo/space_player.py
```

The outputs in `build/` are `NaturalGaze-Space.mp4`, `NaturalGaze-Space.html`,
`space-chapters.json` and `pursuit-pulses.json`. The original cut uses
separate filenames. The player is self-contained and can be viewed offline.
The timestamps in its gold buttons are measured from the start of the
current film chapter. Velocity traces use the original movement time.
