"""Validate true 3D marks, real eye rays, and timings in the second cut."""
from math import dist, isclose
import unittest
from space_film import setup
from space_map import hit, meeting, W, H
from naturalgaze import bearing
from naturalgaze.geometry import sub
from studies import RATE, FPS


class SpatialChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.takes = {sh.key:sh for sh in setup()}

    def test_angles_and_ray_endpoints(self):
        for sh in self.takes.values():
            if sh.key == 'replay':
                continue
            for p in sh.frames[::4]:
                target = sh.camera.project(p.target)
                self.assertTrue(19 < target[0] < W-19 and 19 < target[1] < H-19)
                for (o,ray),error in zip(p.rays(),p.errors()):
                    end = hit(p,o,ray)
                    self.assertAlmostEqual(dist(p.center,end),dist(p.center,p.target),places=9)
                    if error < 1e-8:
                        self.assertLess(dist(end,p.target),1e-8)
                    x,y = sh.camera.project(end)
                    self.assertTrue(6 < x < W-6 and 6 < y < H-6)

    def test_lock_and_comparison(self):
        a,b = (self.takes[key] for key in ('lock','compare'))
        self.assertEqual(a.frames,b.frames)
        self.assertEqual(len({p.target for p in a.frames}),1)
        self.assertLess(max(max(p.errors()) for p in b.frames),1e-10)
        self.assertGreater(max(max(p.errors()) for p in b.control),20)

    def test_depth_marker_is_an_actual_binocular_intersection(self):
        for name in ('slow','quick'):
            shot=self.takes[name]
            for p in shot.frames:
                intersection=meeting(p)
                self.assertIsNotNone(intersection)
                x,y=shot.camera.project(intersection)
                self.assertTrue(15<x<W-15 and 15<y<H-15)
                for o,ray in p.rays():
                    self.assertLess(dist(bearing(sub(intersection,o)),bearing(ray)),1e-7)
            self.assertLess(dist(meeting(shot.frames[0]),shot.frames[0].target),1e-7)
            self.assertLess(dist(meeting(shot.frames[-1]),shot.frames[-1].target),1e-7)

    def test_switches_do_not_invent_a_shared_fixation(self):
        for name in ('exo','eso','patternA','patternV','letter'):
            shot=self.takes[name]
            self.assertTrue(all(meeting(p) is None for p in shot.frames))
            for p in shot.frames[::12]:
                if p.saccade=='switch':
                    self.assertEqual(p.target,shot.frames[round(RATE*p.time)-1].target)
        for name in ('exo','eso'):
            self.assertEqual(len({p.target for p in self.takes[name].frames}),1)

    def test_explicit_motion_rates(self):
        self.assertEqual(len(self.takes),18)
        for sh in self.takes.values():
            self.assertTrue(isclose(len(sh.metrics),sh.duration*RATE*sh.rate))
            self.assertTrue(isclose(round(sh.duration*FPS),sh.duration*FPS))
        start,fast,sweep,repeat=(self.takes[k] for k in ('track','fast','sweep','catch'))
        self.assertEqual([len(s.pulses) for s in (start,fast,sweep,repeat)],[6,6,8,2])
        self.assertEqual([p['exposures'] for p in start.pulses],[2,2,2,2,2,1])
        self.assertTrue(all(1.94<abs(p['amplitude'])<3.36 for p in start.pulses))
        self.assertTrue(all(5.0<abs(p['amplitude'])<8.25 for p in fast.pulses))
        self.assertEqual(sweep.frames[892:1072],repeat.frames)
        self.assertEqual(repeat.metrics,sweep.metrics[892:1072])
        self.assertEqual(repeat.camera.scale,fast.camera.scale)
        for a,b in zip(repeat.frames, repeat.frames[1:]):
            self.assertAlmostEqual((bearing(b.target)[0]-bearing(a.target)[0])*RATE,-84.,places=7)
        for mark in repeat.pulses:
            self.assertTrue(4.5<abs(mark['amplitude'])<4.6)
            self.assertTrue(35<mark['ms']<36)


if __name__=='__main__':
    unittest.main()
