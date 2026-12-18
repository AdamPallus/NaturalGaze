"""Read a shot from JSON and emit sampled poses. See docs/cli.md."""

import argparse
from bisect import bisect_right
from dataclasses import asdict
import json
from math import isfinite
from pathlib import Path
import sys

from . import Gaze, Head, Strabismus, Performance
from .geometry import interpolate_rotation, lerp


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _fields(obj, path, required, optional=""):
    if not isinstance(obj, dict):
        raise ValueError(f"{path} must be an object")
    missing = set(required.split()) - obj.keys()
    extra = obj.keys() - set((required + " " + optional).split())
    if extra:
        raise ValueError(f"{path} has unknown field {min(extra)!r}")
    if missing:
        raise ValueError(f"{path} requires {min(missing)!r}")


def _number(x, path):
    if type(x) not in (int, float) or not isfinite(x):
        raise ValueError(f"{path} must be a finite number")
    return x


def _vector(v, path, n=3):
    if not isinstance(v, list) or len(v) != n:
        raise ValueError(f"{path} must be an array of {n} numbers")
    return tuple(_number(x, path) for x in v)


def _array(a, path):
    if not isinstance(a, list) or not a:
        raise ValueError(f"{path} must be a nonempty array")
    return a


def _alignment(spec):
    _fields(spec, "strabismus", "kind angle", "pattern spread fixating curve")
    params = dict(spec)
    for key in ("angle", "spread"):
        if key in params:
            _number(params[key], f"strabismus.{key}")
    if "curve" in params:
        points = _array(params["curve"], "strabismus.curve")
        params["curve"] = tuple(_vector(p, "strabismus.curve[]", 2) for p in points)
    return Strabismus(**params)


def _keyframes(keys, path, *, skull=False):
    """Absolute times, endpoint holds, linear position and shortest-arc nlerp."""
    times, values = [], []
    for i, key in enumerate(_array(keys, path)):
        where = f"{path}[{i}]"
        if skull:
            _fields(key, where, "time", "center angles rotation")
            if ("angles" in key) == ("rotation" in key):
                raise ValueError(f"{where} needs exactly one of angles or rotation")
            center = _vector(key.get("center", [0, 0, 0]), f"{where}.center")
            if "angles" in key:
                value = Head.angles(*_vector(key["angles"], f"{where}.angles"), center=center)
            else:
                value = Head(center, _vector(key["rotation"], f"{where}.rotation", 4))
            # q and -q have the same orientation. Keep components continuous
            # through key times for consumers that interpolate components.
            if values and sum(a * b for a, b in zip(values[-1].rotation, value.rotation)) < 0:
                value = Head(center, tuple(-v for v in value.rotation))
        else:
            _fields(key, where, "time point")
            value = _vector(key["point"], f"{where}.point")
        t = _number(key["time"], f"{where}.time")
        if times and t <= times[-1]:
            raise ValueError(f"{where}.time must increase strictly")
        times.append(t)
        values.append(value)

    def sample(t):
        i = bisect_right(times, t)
        if i == 0 or i == len(times):
            return values[0 if i == 0 else -1]
        a, b = values[i - 1], values[i]
        f = (t - times[i - 1]) / (times[i] - times[i - 1])
        if skull:
            return Head(lerp(a.center, b.center, f), interpolate_rotation(a.rotation, b.rotation, f))
        return lerp(a, b, f)

    return sample


def solve(shot):
    """Turn a decoded JSON shot into a JSON-serializable pose document."""
    _fields(shot, "shot", "duration cues", "fps ipd follow initial neck head strabismus targets settle")
    duration = _number(shot["duration"], "duration")
    fps = _number(shot.get("fps", 24), "fps")
    ipd = _number(shot.get("ipd", 0.064), "ipd")
    named = "targets" in shot
    options = {}
    if "settle" in shot:
        if not named:
            raise ValueError("settle requires named targets")
        options["settle"] = _number(shot["settle"], "settle")
    if named:
        marks = shot["targets"]
        if not isinstance(marks,dict) or not marks:
            raise ValueError("targets must be a nonempty object")
        targets = {}
        for name, mark in marks.items():
            where = f"targets.{name}"
            if isinstance(mark, list) and mark and isinstance(mark[0],dict):
                targets[name] = _keyframes(mark, where)
            else:
                targets[name] = _vector(mark, where)
        options["targets"] = targets
    if "initial" in shot:
        options["initial"] = _vector(shot["initial"], "initial", 2)
    factory = Performance if named else Gaze
    gaze = factory(
        **options,
        ipd=ipd,
        follow=_number(shot.get("follow", 1), "follow"),
        neck=_vector(shot.get("neck", [0, 0, 0]), "neck"),
        head=_keyframes(shot["head"], "head", skull=True) if "head" in shot else None,
        strabismus=_alignment(shot["strabismus"]) if "strabismus" in shot else None,
    )
    for i, cue in enumerate(_array(shot["cues"], "cues")):
        path = f"cues[{i}]"
        _fields(cue, path, "time", "look track switch follow")
        t = _number(cue["time"], f"{path}.time")
        if not 0 <= t <= duration:
            raise ValueError(f"{path}.time falls outside the shot")
        if len(cue.keys() & {"look", "track", "switch"}) != 1:
            raise ValueError(f"{path} needs exactly one of look, track or switch")
        if "follow" in cue and "switch" in cue:
            raise ValueError(f"{path}.follow applies only to look or track")
        follow = _number(cue["follow"], f"{path}.follow") if "follow" in cue else None
        if named and "track" in cue:
            raise ValueError(f"{path} use look with a named target path")
        if named and "look" in cue:
            gaze.look_at(cue["look"], at=t, follow=follow)
        elif "look" in cue:
            gaze.look(t, _vector(cue["look"], f"{path}.look"), follow=follow)
        elif "track" in cue:
            gaze.track(t, _keyframes(cue["track"], f"{path}.track"), follow=follow)
        else:
            gaze.switch(t, cue["switch"])
    poses = gaze.sample(duration=duration, fps=fps)
    result = {"duration": duration, "fps": fps, "ipd": ipd,
              "poses": [dict(asdict(p), errors=p.errors(ipd)) for p in poses]}
    if named:
        for row in result["poses"]:
            row["attention"] = gaze.attention(row["time"])
        result["findings"] = [asdict(issue) for issue in gaze.review(poses)]
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="naturalgaze", description="Sample binocular gaze and head motion. Write JSON to stdout.",
        epilog='Example input: {"duration":1,"cues":[{"time":0,"look":[0,2,0]}]}',
    )
    parser.add_argument("scene", nargs="?", default="-", help="shot JSON file, or - for stdin (default)")
    args = parser.parse_args(argv)
    try:
        data = sys.stdin.read() if args.scene == "-" else Path(args.scene).read_text(encoding="utf-8")
        result = solve(json.loads(data, object_pairs_hook=_object))
        print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        print(f"naturalgaze: {exc}", file=sys.stderr)
        return 2
    return 0
