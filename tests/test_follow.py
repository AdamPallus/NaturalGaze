"""Moving and stationary attention share one cue and an optional late head turn."""
from math import dist
from pathlib import Path
import sys
import unittest

from naturalgaze import Performance, bearing, rotate
from naturalgaze.cli import solve

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'examples'))
import bee
sys.path.pop(0)


def version(p):
    return (bearing(p.left)[0]+bearing(p.right)[0])/2


def head(p):
    return bearing(rotate(p.head, (0,1,0)))


class Following(unittest.TestCase):
    def test_bee_uses_one_cue_and_one_target(self):
        actor = bee.performance()
        poses = actor.sample(bee.DURATION, fps=120)
        self.assertEqual(actor.review(poses), [])
        self.assertTrue(all(p.target == bee.bee(p.time) for p in poses))
        self.assertTrue(all(actor.attention(p.time) == 'bee' for p in poses))
        self.assertFalse(any(p.saccade == 'shift' for p in poses))
        self.assertTrue(any(p.saccade == 'catch-up' for p in poses))
        self.assertLess(max(poses[960].errors()), 1e-5)
        self.assertGreater(max(p.vergence for p in poses), 19.)
        self.assertLess(min(p.vergence for p in poses), 7.)
        self.assertLess(dist(head(poses[0]), head(poses[-1])), .01)
        self.assertLess(dist(poses[0].left, poses[-1].left), .0002)

    def test_landing_keeps_depth_and_resumes_with_latency(self):
        takes = [bee.performance(settle=s).sample(8.55, fps=120) for s in (0.,.5,1.)]
        for take in takes:
            self.assertEqual(take[:721], takes[0][:721])
            self.assertLess(max(max(p.errors()) for p in take[780:990]), .01)
            self.assertGreater(take[960].vergence, 7.)
            self.assertLess(dist(head(take[996]),head(take[1014])),.01)
        self.assertAlmostEqual(version(takes[0][960]), -10.4, delta=.1)
        self.assertAlmostEqual(version(takes[1][960]), -5.2, delta=.1)
        self.assertAlmostEqual(version(takes[2][960]), 0., delta=.01)

    def test_hold_recenters_about_offset_pivot_and_keeps_fixation(self):
        marks = {'start':(0.,1.,0.), 'page':(.11,.32,-.25)}
        actor = Performance(marks, neck=(.016,.066,.044))
        actor.follow('start').follow('page',at=.45)
        poses = actor.sample(2.65, fps=120)
        self.assertGreater(abs(bearing(poses[100].right)[1]),8.)
        self.assertLess(abs(version(poses[-1])), .01)
        self.assertLess(abs(bearing(poses[-1].right)[1]), .01)
        self.assertLess(max(max(p.errors()) for p in poses[155:]), .01)
        self.assertEqual(actor.sample(2.65,120,start=1.25), poses[150:])

    def test_still_opening_authored_pose_and_eyes_only(self):
        for options in (dict(initial=(7.,-2.)), dict(follow=0.)):
            actor = Performance({'flower':bee.FLOWER},**options).follow('flower')
            poses = actor.sample(2.5)
            self.assertTrue(all(p.head == poses[0].head for p in poses))

    def test_no_jump_when_settling_is_interrupted(self):
        actor = Performance({'left':(-.4,.7,0.),'right':(.36,.65,0.)})
        actor.follow('left').follow('right',at=.6)
        poses = actor.sample(1.0,480)
        prior, now, after = [head(poses[i])[0] for i in (287,288,289)]
        self.assertLess(abs(now-prior),.12)
        self.assertLess(abs(after-2*now+prior),.02)

    def test_json_settle_validation_and_effect(self):
        shot = dict(duration=2.,targets={'flower':list(bee.FLOWER)},cues=[dict(time=0,look='flower')])
        full, off = [solve(dict(shot,settle=s))['poses'] for s in (1,0)]
        self.assertNotEqual(full[-1]['head'], off[-1]['head'])
        for s in (-.1,1.1,float('nan')):
            with self.assertRaises(ValueError):
                Performance(shot['targets'],settle=s)
            with self.assertRaises(ValueError):
                solve(dict(shot,settle=s))
        with self.assertRaises(ValueError):
            solve(dict(duration=1.,settle=.5,cues=[dict(time=0,look=[0,1,0])]))
