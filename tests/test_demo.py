"""Keep the sales demonstration and the actual package in sync, without rendering."""
import sys
import unittest
from pathlib import Path

from naturalgaze import Gaze, Head

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'demo'))
from studies import RATE, studies
sys.path.pop(0)


class Demonstration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shots = {shot.key: shot.solve() for shot in studies()}

    def test_same_head_without_compensation(self):
        shot = self.shots['compare']
        self.assertEqual(self.shots['lock'].frames, shot.frames)
        self.assertTrue(all(a.head == b.head and a.center == b.center
                            for a, b in zip(shot.frames, shot.control)))
        self.assertLess(max(max(p.errors()) for p in shot.frames), 1e-8)
        self.assertGreater(max(max(p.errors()) for p in shot.control), 20.)

    def test_same_endpoints_and_faster_depth_change(self):
        slow, quick = self.shots['slow'], self.shots['quick']
        for i in (0, 800, -1):
            self.assertAlmostEqual(slow.frames[i].vergence, quick.frames[i].vergence, places=6)
        half = (slow.frames[0].vergence + slow.frames[800].vergence)/2
        def halfway(shot):
            return next(p.time for p in shot.frames if p.vergence >= half) - .72
        self.assertTrue(.035 < halfway(quick) < .045)
        self.assertTrue(.07 < halfway(slow) < .09)

    def test_head_moves_through_the_smooth_and_fast_parts(self):
        track = self.shots['track']
        self.assertEqual(len(track.events), 6)
        for start, end, kind in track.events:
            self.assertEqual(kind, 'catch-up')
            self.assertGreater(abs(track.metrics[end][0] - track.metrics[start][0]), .02)
        self.assertGreater(max(abs(m[0]) for m in track.metrics), 18)
        self.assertTrue(any(not p.saccade and abs(track.metrics[i][1] -
                            track.metrics[i-1][1])*RATE > 20
                            for i, p in enumerate(track.frames) if i))
        self.assertLess(max(track.frames[-1].errors()), .001)

    def test_unreachable_target_reports_limit(self):
        p = Gaze(follow=0).look(0, (3., 1., .1)).sample(0)[0]
        self.assertTrue(p.limited)
        self.assertGreater(min(p.errors()), 20)

    def test_fractional_time_at_boundary_and_noninteger_rate(self):
        g = Gaze(head=lambda t: Head.angles(20*t, center=(0, .1*t, 0)))
        g.look(0, (.02, .4, .01))
        self.assertEqual(len(g.sample(1-1e-11, 24)), 25)
        for p in g.sample(1.1, fps=24000/1001):
            self.assertAlmostEqual(p.center[1], .1*p.time)
            self.assertLess(max(p.errors()), 1e-8)
