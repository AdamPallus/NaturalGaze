"""The directing interface is exercised with no Blender or external data."""
import json
from dataclasses import replace
from math import dist, sin
from pathlib import Path
import unittest

from naturalgaze import Gaze, Head, Performance, Strabismus, bearing, direction, rotate
from naturalgaze.cli import solve

NECK = (0, .066, .044)
PAGE = (.084, .41, -.243)
FACE = (0, .74, 0)


def sweep(t):
    return tuple(8*x for x in direction(40*min(1.1, max(0., t-.55))))


def yaw(p):
    return bearing(rotate(p.head, (0., 1., 0.)))[0]


class Acting(unittest.TestCase):
    def test_posture_and_pose_continuity(self):
        reader = Performance({'page': PAGE, 'face': FACE}, neck=NECK, settle=0.)
        reader.look_at('page', at=0).look_at('face', at=.45).look_at('page', at=1.)
        poses = reader.sample(2., 480)
        self.assertEqual(reader.review(poses), [])
        self.assertLess(max(abs(bearing(p.right)[1]) for p in poses), 19.)
        self.assertLess(bearing(rotate(poses[-1].head, (0,1,0)))[1], -17.)
        self.assertAlmostEqual(bearing(poses[-1].right)[1], -10., delta=1.)
        for p in poses:
            lever = rotate(p.head, NECK)
            self.assertLess(dist(p.center, tuple(x-y for x,y in zip(lever, NECK))), 1e-9)
        self.assertEqual(reader.attention(.9999), 'face')
        self.assertEqual(reader.attention(1.), 'page')
        self.assertEqual(reader.sample(2., 480, start=1.075), poses[516:])

    def test_repeated_attention_preserves_pursuit_and_cuts(self):
        actor = Performance({'hand':sweep}, neck=NECK).look_at('hand', at=0.)
        uninterrupted = actor.sample(2., 240)
        actor.look_at('hand', at=.75)
        self.assertEqual(actor.sample(2., 240), uninterrupted)
        self.assertEqual(actor.sample(2., 240, start=.75), uninterrupted[180:])
        self.assertTrue(any(p.saccade=='catch-up' for p in uninterrupted))
        self.assertAlmostEqual(yaw(uninterrupted[150]), 0.)
        self.assertLess(abs(bearing(uninterrupted[372].left)[0]), 3.)
        self.assertTrue(all(p.target == sweep(p.time) for p in uninterrupted))

    def test_target_speed_and_position(self):
        peaks = []
        for offset in (-18,0,18):
            plan = Performance({'hand':sweep}, initial=(-offset,0)).look_at('hand', at=0.)
            poses = plan.sample(1.1, 480)
            self.assertAlmostEqual(yaw(poses[263]), -offset)
            peaks.append(max((yaw(p)-yaw(q))*480 for p,q in zip(poses[265:505],poses[264:504])))
        self.assertTrue(peaks[0]<40<peaks[1]<peaks[2])

    def test_eye_only_and_gestures(self):
        actor = Performance({'listener': FACE}, neck=NECK,
                            gesture=lambda t: (sin(6*t), 6*sin(4*t), 5*t))
        actor.look_at('listener', at=0)
        poses = actor.sample(1., fps=30000/1001)
        self.assertNotEqual(poses[0].head, poses[-1].head)
        self.assertLess(max(max(p.errors()) for p in poses), 1e-7)
        actor = Performance({'page': PAGE}, follow=0).look_at('page',at=0)
        poses = actor.sample(1.)
        self.assertTrue(all(p.head == Head().rotation for p in poses))
        self.assertIn('sustained_pitch', {f.kind for f in actor.review(poses)})

    def test_preserve_existing_take_and_alignment(self):
        options = dict(head=lambda t: Head.angles(10*sin(t), -6, 3, center=(.03*t,0,0)),
                       strabismus=Strabismus('exo', 7, 'A', 10, 'right'))
        g = Gaze(**options).look(0, FACE).switch(.7, 'left')
        a = Performance({'listener':FACE}, **options).look_at('listener', at=0).switch(.7,'left')
        self.assertEqual(a.sample(2., 60),g.sample(2., 60))
        self.assertEqual(a.review(a.sample(2.),yaw=40),[])

    def test_report_miss_and_impossible_glance(self):
        p = Performance({'mark': FACE}).look_at('mark',at=0)
        poses = p.sample(1.)
        poses[-1] = replace(poses[-1],left=direction(5.))
        self.assertEqual([issue.kind for issue in p.review(poses)],['miss'])
        p = Performance({'mark':(1,.1,0)},follow=0).look_at('mark',at=0)
        self.assertIn('limited',{f.kind for f in p.review(p.sample(.1))})

    def test_directing_errors(self):
        a = Performance({'page':PAGE})
        for op in (lambda:a.sample(1.),lambda:a.look_at('page',at=.1),
                   lambda:a.look_at('bad',at=0),lambda:a.attention(0.),
                   lambda:Performance({},head=Head),
                   lambda:Performance({'page':PAGE},head=Head,gesture=lambda t:(0,0,0))):
            with self.assertRaises(ValueError):
                op()
        a.look_at('page',at=0)
        with self.assertRaises(ValueError):
            a.look_at('page',at=.2,follow=0)
        with self.assertRaises(ValueError):
            a.sample(.2,start=.3)

    def test_named_json(self):
        path = Path(__file__).resolve().parents[1]/'examples/attention.json'
        shot = json.loads(path.read_text())
        result = solve(shot)
        self.assertEqual(result['findings'],[])
        self.assertEqual(result['poses'][120]['attention'],'listener.eyes')
        self.assertEqual(result['poses'][-1]['attention'],'page.next')
        self.assertGreater(result['poses'][120]['target'][0],0)
        for cue in ({'time':0,'look':'missing'},{'time':0,'look':[1,1,1]},
                    {'time':0,'track':'listener.eyes'}):
            with self.assertRaises(ValueError):
                solve(dict(shot,cues=[cue]))
