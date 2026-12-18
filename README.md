# NaturalGaze

**Tell a character what to look at.** NaturalGaze animates both eyes and the head in 3D. Keep eye contact through a nod, shift attention to another speaker, or follow a bee all the way to a flower.

[Install](#install) · [Blender](docs/blender.md) · [JSON CLI](docs/cli.md) · [Agent skill](skills/naturalgaze/SKILL.md) · [Motion studies](demo/SPACE.md)

![The same head turn twice. Eyes drift away from the camera above and stay on target below. The right panel shows both sightlines.](docs/media/stabilization.gif)

**Watch the pupils.** Both faces have exactly the same head animation. Above, the eyes stay fixed in their sockets. Below, gaze stabilization compensates for the turn. On the right, the dashed lines show where the unstabilized eyes point.

## What it animates

| Direction | Motion |
| --- | --- |
| Keep looking at the camera during a nod | [Gaze stabilization](docs/models.md#stabilization) with VOR-like counterrotation and compensation for head translation |
| Look from one speaker to another | [Coordinated gaze shifts](docs/models.md#coordinated-shifts) with rapid saccades and variable head contribution |
| Follow a moving object | [Head-free smooth pursuit](docs/pursuit.md), catch-up saccades and adjustable recentering after a stop |
| Look from a face to a nearby letter | [Vergence](docs/vergence.md), including slow depth changes and faster disjunctive saccades |
| Change which eye holds fixation | Optional [strabismus](docs/models.md#alternating-fixation-and-patterns) with esotropia, exotropia, A/V patterns and cued viewing-eye switches |

The solver uses published eye movement research, including macaque studies, and choices made for animation. It generates synthetic poses. It requires no training data, tracking hardware or network service. See the [model notes](docs/models.md) for assumptions and limitations.

## Install

Python 3.10 or later, with no runtime dependencies for the solver. Install the versioned wheel or download it from [GitHub Releases](https://github.com/AdamPallus/NaturalGaze/releases).

```sh
python -m pip install https://github.com/AdamPallus/NaturalGaze/releases/download/v0.3.0/naturalgaze-0.3.0-py3-none-any.whl
```

From a source checkout, run `python -m pip install .`. Inside Blender you can add the checkout's `src` directory to `sys.path` and [bind a rig](docs/blender.md) without installing anything.

## Follow a moving target

This example runs with just the installed package. A single cue stays active while the object moves, comes closer and stops.

```python
from naturalgaze import Performance

def bee(t):
    u = min(t / 2, 1)
    return (-0.20 + 0.40*u, 0.75 - 0.32*u, 0.08*u)

kay = Performance({"bee": bee}, neck=(0, 0.066, 0.044))
kay.follow("bee")
poses = kay.sample(4, fps=120)
print(len(poses), kay.review(poses))
```

[![Kay tracking a bee in a garden with a synchronized close-up of his eyes](docs/media/kay-and-the-bee.png)](docs/media/kay-and-the-bee.png)

[The full bee example](examples/bee.py) runs a 17-second flight with a landing and a close pass. The example supplies the trajectory and generates poses for your rig. Kay's portrait, clothing and garden are shown here as an example of a production integration. Those assets stay with the film.

Use `follow` in the constructor to vary how much the head moves. Use `settle` from 0 to 1 for the extra head turn during long holds. Cue a new target only when attention changes. See [directing across cuts](docs/directing.md).

## Fix drifting eyes in an existing shot

Pass the evaluated head pose and eye midpoint at each time. Apply just the two eye directions to preserve the original performance.

```python
from math import sin
from naturalgaze import Gaze, Head

def head(t):
    return Head.angles(yaw=18*sin(3*t), pitch=5*sin(2*t),
                       center=(0.04*sin(t), 0, 0))

gaze = Gaze(ipd=0.064, head=head).look(0, (0, 1.2, 0))
poses = gaze.sample(duration=2, fps=60)
assert not any(p.limited for p in poses)
assert max(max(p.errors(gaze.ipd)) for p in poses) < 0.001
```

Use metres, degrees and absolute seconds. In the character's neutral frame **+X is anatomical right, +Y forward, +Z up**. The origin is the neutral eye midpoint. Each pose gives an absolute head quaternion in WXYZ order and two head-local unit rays, `left` and `right`. Apply the head rotation once. Use `pose.rays(gaze.ipd)` for world-space rays.

## Use from another engine or an AI agent

Send [a shot](examples/attention.json) to the command line and read the [pose schema](docs/cli.md#output). With a checkout, these commands produce a JSON take and run the full bee example.

```sh
python -m naturalgaze examples/attention.json > poses.json
python examples/bee.py
```

An agent can start with [AGENTS.md](AGENTS.md) or use the portable [NaturalGaze skill](skills/naturalgaze/SKILL.md). For clients that support Agent Skills, copy the `skills/naturalgaze` folder into the client's skills directory. The skill explains how to choose targets, preserve head animation and verify the resulting sightlines.

## Explore the motion

[Download the interactive player](https://github.com/AdamPallus/NaturalGaze/releases/download/v0.3.0/NaturalGaze-Studies.html) and open it locally. The 18 studies use a simple procedural head with a second camera showing the targets in 3D. Try the fast crossing at 31 seconds, then the slowed replay at 35.25 seconds. The original footage uses the project's working title, Oculomotor. [Chapter guide and build instructions](demo/SPACE.md).

## Credit and license

Created by **Adam Pallus**. [MIT license](LICENSE). You can use, modify, redistribute and sell the software. Keep the copyright and license notice with copies or substantial portions of the software.

If you use NaturalGaze in an animation, a credit in the production notes, description or credits is appreciated. Screen credit is optional.

> Eye and head animation with [NaturalGaze](https://github.com/AdamPallus/NaturalGaze) by Adam Pallus.

For a software citation, see [CITATION.cff](CITATION.cff). The research references are in the [model](docs/models.md), [pursuit](docs/pursuit.md) and [vergence](docs/vergence.md) notes.
