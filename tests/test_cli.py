import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from naturalgaze.cli import main


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "shot.json"
FIRST = {"time": 0, "look": [0, 2, 0]}


class CliTests(unittest.TestCase):
    def invoke(self, data="", *args, status=0):
        stream = io.StringIO(data if isinstance(data, str) else json.dumps(data))
        out, err = io.StringIO(), io.StringIO()
        with patch.multiple("sys", stdin=stream, stdout=out, stderr=err):
            result = main(list(args))
        self.assertEqual(result, status, err.getvalue())
        if status == 0:
            self.assertEqual(err.getvalue(), "")
            return json.loads(out.getvalue())
        self.assertEqual(out.getvalue(), "")
        self.assertTrue(err.getvalue().startswith("naturalgaze: "))
        return err.getvalue()

    def test_example_file_and_stdin_are_identical(self):
        shot = self.invoke("", str(EXAMPLE))
        self.assertEqual(shot, self.invoke(EXAMPLE.read_text(), "-"))
        self.assertEqual(shot["fps"], 24)
        self.assertEqual(shot["ipd"], 0.064)
        poses = shot["poses"]
        self.assertNotEqual(poses[0]["head"], poses[18]["head"])
        self.assertLess(max(max(p["errors"]) for p in poses[:24]), 1e-5)
        self.assertEqual(poses[-1]["target"], [-0.3, 2, 0.08])
        self.assertLess(max(poses[-1]["errors"]), 1e-5)
        self.assertFalse(any(p["limited"] for p in poses))

    def test_linear_track_and_shortest_quaternion_path(self):
        shot = self.invoke({
            "duration": 1.5, "fps": 20, "ipd": 0.07,
            "head": [{"time": 0, "rotation": [1, 0, 0, 0]},
                     {"time": 1, "rotation": [-1, 0, 0, 0], "center": [0.2, 0, 0]}],
            "cues": [{"time": 0, "track": [{"time": 0, "point": [0, 3, 0]},
                                            {"time": 1, "point": [0.8, 3, 0]}]}],
        })
        self.assertEqual(shot["ipd"], 0.07)
        middle = shot["poses"][10]
        self.assertEqual(middle["time"], 0.5)
        self.assertEqual(middle["center"], [0.1, 0, 0])
        self.assertEqual(middle["head"], [1, 0, 0, 0])
        self.assertEqual(shot["poses"][-1]["head"], middle["head"])
        self.assertEqual(middle["target"], [0.4, 3, 0])
        self.assertEqual(shot["poses"][-1]["target"], [0.8, 3, 0])

    def test_switch_keeps_same_target(self):
        poses = self.invoke({
            "duration": 1,
            "strabismus": {"kind": "exo", "angle": 8, "pattern": "A", "spread": 5},
            "cues": [FIRST, {"time": 0.2, "switch": "right"}],
        })["poses"]
        self.assertEqual(poses[0]["target"], poses[-1]["target"])
        self.assertEqual(poses[0]["fixating"], "left")
        self.assertEqual(poses[-1]["fixating"], "right")
        self.assertLess(poses[0]["errors"][0], 1e-5)
        self.assertLess(poses[-1]["errors"][1], 1e-5)

    def test_invalid_data_has_no_partial_output(self):
        base = {"duration": 1, "cues": [FIRST]}
        bad = [
            "", "[]", '{"duration":1,"duration":1}', {**base, "fps": True},
            {**base, "fps": float("nan")}, {**base, "ipd_mm": 64},
            {**base, "head": [{"time": 0, "angles": [0, 1, 2], "extra": 1}]},
            {**base, "head": [{"time": 0, "rotation": [0, 0, 0, 0]}]},
            {**base, "strabismus": {"kind": "exo", "angle": "6"}},
            {**base, "cues": []}, {**base, "cues": [{**FIRST, "switch": "right"}]},
            {**base, "cues": [{**FIRST, "look": [0, "2", 0]}]},
            {**base, "cues": [{**FIRST, "time": 2}]},
            {**base, "cues": [{"time": 0, "track": [
                {"time": 0, "point": [1, 2, 0]}, {"time": 0, "point": [1, 2, 1]}]}]},
        ]
        for scene in bad:
            with self.subTest(scene=scene):
                self.invoke(scene, status=2)
        self.invoke("", str(EXAMPLE.parent / "missing-file.json"), status=2)
