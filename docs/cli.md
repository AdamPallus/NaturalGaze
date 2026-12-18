# JSON interface

After installation, run either command. The first uses the [example shot](../examples/shot.json)
from the package source. It holds a distant point while the head turns, shifts
down to a nearby object, then pursues that object as it recedes.

```sh
python -m naturalgaze examples/shot.json > poses.json
echo '{"duration":1,"cues":[{"time":0,"look":[0,2,0]}]}' | naturalgaze -
```

Omit the filename or use `-` for stdin. Each invocation reads one JSON object
and writes one JSON object to stdout. Invalid input exits with status 2 and
a diagnostic on stderr. Unknown and duplicate keys fail validation.

## Named targets

Run `python -m naturalgaze examples/attention.json` for a full example.
With a top-level `targets` object, the solver uses [Performance](directing.md).
Each entry maps a name to an XYZ point or a time-ordered array of
`{"time": seconds, "point": [x,y,z]}` keys. Use the name in a `look` cue for
both kinds. The output adds `attention` per pose and a `findings` array for
the take. Omit `initial` to start in a relaxed pose. The original numeric
format below retains its original behavior.

```json
{
  "duration": 2,
  "targets": {"page": [0, 0.41, -0.243], "listener": [0, 0.74, 0]},
  "cues": [{"time": 0, "look": "page"}, {"time": 1.15, "look": "listener"}]
}
```

## Input

Times are absolute shot seconds. Coordinates are metres with +X to the
character's right, +Y forward and +Z up. Angles are degrees.

| Field | Meaning |
| --- | --- |
| `duration` | Required shot length, in seconds |
| `cues` | Required array of timed actions |
| `fps` | Output samples per second, default 24, maximum 480 |
| `ipd` | Distance between eye centers, default 0.064 m |
| `initial` | Starting head [yaw, pitch], default [0, 0] |
| `neck` | Vector from neck pivot to eye midpoint in the neutral pose, default [0, 0, 0] |
| `follow` | Automatic head contribution from 0 to 1, default 1 |
| `settle` | Named targets only. Amount of additional centering on long holds, 0 to 1. Default 1. Use 0 for the 0.2 posture |
| `head` | Existing head animation. Omit `initial`, `neck` and automatic turn controls when supplying this |
| `strabismus` | Optional persistent alignment settings |

Start with a `look` or `track` at time 0 to define the initial fixation.
Give each cue a `time` and one action. Subsequent times specify motion onset.
Keep target cues in strictly increasing order. A separate series of `switch`
cues can share times with target cues. The optional `follow` on a `look`
or `track` overrides the automatic contribution for that cue.

```json
{
  "duration": 2,
  "strabismus": {"kind":"exo", "angle":9, "pattern":"A", "spread":6},
  "cues": [
    {"time":0, "look":[0,2,0]},
    {"time":0.5, "switch":"right"},
    {"time":1, "track":[
      {"time":1, "point":[0,2,0]},
      {"time":1.8, "point":[0.4,2,0.6]}
    ]}
  ]
}
```

For `strabismus` give `kind` as `exo` or `eso` and a nonnegative `angle`.
Optional `fixating` starts on `left` (default) or `right`. Pair `pattern`
(`A` or `V`) with a positive `spread` across elevations −25° to +25°.
For a custom `curve`, use `angle: 0`, omit the pattern and supply ascending
[elevation, signed deviation] pairs. Positive deviation means exo.

Both `track` and `head` take nonempty key arrays with strictly increasing
times. Positions interpolate linearly and hold at each end. Head keys have
`time`, optional absolute eye midpoint `center` (defaults to origin per key),
and either `angles` [yaw right, pitch up, roll right ear down] or `rotation`
[w, x, y, z]. Head quaternions use shortest-path normalized linear interpolation.
For an existing performance, send the evaluated head pose at each frame
or subframe you need to preserve.

## Output

The result contains `duration`, `fps`, `ipd` and `poses`. Samples run from
zero through the last frame time at or before the requested duration.
At 24 fps the four-second example includes 97 poses. Omit the final pose
for an exclusive end frame.

| Pose field | Interpretation |
| --- | --- |
| `time` | Shot time in seconds |
| `center`, `target` | Absolute eye midpoint and attended XYZ point |
| `head` | Absolute WXYZ quaternion |
| `left`, `right` | Anatomical eye unit directions in **head-local** coordinates |
| `vergence` | Signed horizontal left yaw minus right yaw in degrees |
| `saccade` | `null`, `shift`, `catch-up` or `switch` |
| `fixating` | `both`, `left`, `right` or `switching` |
| `limited` | True when an eye reached the motion limit |
| `errors` | Left and right angular misses to the attended point, in degrees |

Apply the head once. Rotate each eye's neutral optical axis toward its local
direction. Check `limited` first if a settled fixation misses the mark. Expect
nonzero errors during movement and in the nonfixating eye with strabismus.
Sample at 120–480 fps to inspect brief events that may fall between film frames.
