# Reproduce the NaturalGaze studies

The browser player is a single local HTML file with its movie and numerical
traces embedded. It runs without a server. The first pass shows the face
at normal speed. Open Traces and switch between angles and velocity to see
the 480 Hz simulation. Click a gold event to park at its nearest mid-saccade
movie frame. Space toggles playback, arrows step at 60 fps, T toggles traces
and L loops the current shot. The replay chapter displays 480 original
samples per second of movement at 1/8 speed. Its velocities use original time.

From the package root, run with Python 3.10+, Pillow, a C++17 compiler, and
FFmpeg with libx264. This build was checked on macOS. The motion library
itself does not require the renderer or any of these optional dependencies.

```sh
PYTHONPATH=src python demo/studies.py
PYTHONPATH=src python demo/film.py --proof
PYTHONPATH=src python demo/film.py
python demo/package_player.py
```

Outputs go to `build/NaturalGaze.mp4` and `build/NaturalGaze.html`.
The scripts use local Avenir Next, Baskerville and SF Mono fonts or fall
back to DejaVu. The portrait is procedurally built from 3D surfaces in
[portrait.cpp](portrait.cpp). Its own camera views a 64 mm eye baseline
from 740 mm. Lid movement, occasional blinks and lighting belong to this
demonstration. The gaze, head and binocular motion come from the same public
Python API an agent uses. The comparison's left control deliberately freezes
the initial eye directions relative to the head.

[studies.py](studies.py) defines the marks, head performance and compound
shots. The gold dot under the pursuit face displays horizontal target angle
from the observer's perspective. The graph uses anatomical yaw. The gaze
trace averages the two world yaw angles. Head angles are absolute, while
the displayed head contributions are displacements since movement onset.
The charts are solver output, independent of the rasterizer.

The depth trials have the same initial and final vergence demands. In one
trial the initial point is eccentric and its distance is adjusted to keep the
initial binocular demand identical. A far point at 2 m on the midline and the
near point at 195 mm give approximately 1.83° and 18.64°. Both actions start
at 720 ms. In the synthetic shots, vergence covers half the change in about
78 ms for depth alone and 38 ms with the simultaneous 20° saccade.

Each chapter is independent. The 14° alternating fixation examples use a fixed
lens target. The A and V examples use identical vertical steps and a 12°
baseline exodeviation with 22° spread. The left eye, on screen right, holds
fixation while the other eye changes its horizontal offset.
