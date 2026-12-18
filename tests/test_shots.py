"""End-to-end checks using the public API and world-space rays."""

from math import cos, dist, hypot, pi, sin
import unittest

from naturalgaze import Gaze, Head, Strabismus, bearing, direction, rotate


def mark(yaw=0, pitch=0, radius=4):
    return tuple(radius * x for x in direction(yaw, pitch))


def head_yaw(pose):
    return bearing(rotate(pose.head, (0, 1, 0)))[0]


def world_yaw(pose):
    # Horizontal trials only. Averaging sight lines at a finite distance
    # differs slightly from aiming from the midpoint.
    return sum(bearing(ray)[0] for _, ray in pose.rays()) / 2


def moving_head(t):
    a = 2 * pi * t
    return Head.angles(15 * sin(a), 9 * cos(2*a), 22 * sin(3*a),
                       center=(.05 * cos(a), .04 * sin(2*a), .05 * sin(3*a)))


class ShiftTests(unittest.TestCase):
    def test_same_shift_different_starting_eye_positions(self):
        # Freedman & Sparks (1997). Compare head displacement up to gaze
        # offset separately from everything that happens after acquisition.
        for sign in (-1, 1):
            contribution, total = [], []
            for initial_eye in (-10, 0, 10):
                g = Gaze(initial=(-sign * initial_eye, 0))
                poses = g.look(0, mark()).look(.25, mark(sign * 30)).sample(1, 480)
                landed = max(i for i, p in enumerate(poses) if p.saccade == 'shift')
                rest = poses[-1]
                self.assertFalse(any(p.limited for p in poses))
                self.assertAlmostEqual(world_yaw(poses[0]), 0, delta=.01)
                self.assertAlmostEqual(world_yaw(poses[landed]), sign * 30, delta=.01)
                self.assertLess(max(rest.errors()), 1e-8)
                start = head_yaw(poses[0])
                contribution.append(sign * (head_yaw(poses[landed]) - start))
                total.append(sign * (head_yaw(rest) - start))
                self.assertGreater(total[-1], contribution[-1] + 5)
            self.assertTrue(0 <= contribution[0] < contribution[1] < contribution[2])
            self.assertTrue(total[0] < total[1] < total[2])

    def test_late_turn_and_large_shift(self):
        for angle in (15, 60):
            poses = Gaze().look(0, mark()).look(.25, mark(angle)).sample(1, 480)
            landing = max(i for i, p in enumerate(poses) if p.saccade == 'shift')
            early = head_yaw(poses[landing])
            if angle == 15:
                self.assertLess(abs(early), .1)
            else:
                self.assertAlmostEqual(angle - early, 35, delta=5)
            self.assertGreater(head_yaw(poses[-1]), early + 3)
            self.assertLess(max(abs(world_yaw(p) - angle) for p in poses[landing:]), .01)

    def test_reachable_large_shifts_avoid_clipping_before_landing(self):
        for yaw, pitch in ((90, 0), (-90, 0), (0, 80), (0, -80), (60, 45)):
            with self.subTest(yaw=yaw, pitch=pitch):
                g = Gaze().look(0, mark()).look(.25, mark(yaw, pitch))
                poses = g.sample(1.25, 480)
                self.assertFalse(any(p.limited for p in poses))
                self.assertLess(max(poses[-1].errors()), 1e-8)

    def test_turn_keeps_the_neck_pivot_fixed(self):
        neck = (0, .102, .125)
        poses = Gaze(neck=neck).look(0, mark()).look(.1, mark(-25, 17)).sample(.8)
        for p in poses:
            lever = rotate(p.head, neck)
            pivot = tuple(c - r for c, r in zip(p.center, lever))
            self.assertLess(dist(pivot, tuple(-x for x in neck)), 1e-10)
        self.assertGreater(hypot(*poses[-1].center), .01)
        self.assertLess(max(poses[-1].errors()), 1e-8)

    def test_greater_fraction_of_depth_change_during_combined_movement(self):
        def trace(yaw):
            return Gaze(follow=0).look(0, mark()).look(.25, mark(yaw, 0, .35)).sample(1, 480)

        depth, combined = trace(0), trace(20)
        self.assertTrue(all(p.saccade is None for p in depth))
        self.assertEqual(combined[144].saccade, 'shift')
        self.assertLess(max(depth[-1].errors()), 1e-8)
        self.assertLess(max(combined[-1].errors()), 1e-8)

        def progress(poses):
            baseline = poses[0].vergence
            return (poses[144].vergence - baseline) / (poses[-1].vergence - baseline)

        self.assertGreater(progress(combined), progress(depth) + .15)

    def test_oblique_depth_change_preserves_line_of_sight_throughout(self):
        near, far = mark(30, 25, .15), mark(30, 25, 5)
        poses = Gaze().look(0, far).look(.25, near).look(1.1, far).sample(2, 480)
        self.assertLess(max(poses[480].errors()), 1e-8)
        self.assertLess(max(poses[-1].errors()), 1e-8)
        for previous, p in zip(poses, poses[1:]):
            self.assertIsNone(p.saccade)
            for a, b in ((previous.left, p.left), (previous.right, p.right)):
                # Neither eye can snap to the near target's elevation at onset.
                self.assertLess(dist(bearing(a), bearing(b)), .4)
            # Intersect both rays with a plane one metre ahead. The midpoint
            # of the intersections must stay on the original viewing axis.
            (lx, ly, lz), (rx, ry, rz) = p.left, p.right
            midpoint = ((lx/ly + rx/ry) / 2, 1, (lz/ly + rz/ry) / 2)
            self.assertLess(dist(bearing(midpoint), (30, 25)), 1e-8)
            self.assertAlmostEqual(lz/ly, rz/ry)


class StabilizationTests(unittest.TestCase):
    def test_near_fixation_survives_translation_roll_and_off_grid_sampling(self):
        ipd = .071
        target = (.01, .35, .014)
        shot = Gaze(ipd=ipd, head=moving_head).look(0, target)
        for fps in (24, 24000/1001, 25, 37.5, 59.94, 480):
            for i, p in enumerate(shot.sample(1, fps)):
                self.assertAlmostEqual(p.time, i / fps)
                self.assertEqual(p.target, target)
                self.assertIsNone(p.saccade)
                self.assertFalse(p.limited)
                self.assertLess(dist(p.center, moving_head(p.time).center), 1e-10)
                left, right = p.rays(ipd)
                self.assertAlmostEqual(dist(left[0], right[0]), ipd)
                for origin, ray in (left, right):
                    self.assertAlmostEqual(hypot(*ray), 1)
                    hit = tuple(o + dist(origin, target) * v for o, v in zip(origin, ray))
                    self.assertLess(dist(hit, target), 1e-9)

    def test_no_phantom_intermediate_mark_on_a_cue(self):
        old, new = mark(), mark(-20)
        # Frame 6 precedes the unsampled cue by half a millisecond.
        poses = Gaze().look(0, old).look(.2405, new).sample(.6, 25)
        self.assertEqual(poses[6].target, old)
        self.assertEqual(poses[7].target, new)

    def test_unreachable_fixation_is_reported(self):
        p = Gaze().look(0, mark(80, 45)).sample(0)[0]
        self.assertTrue(p.limited)
        self.assertGreater(min(p.errors()), 1)
        for ray in (p.left, p.right):
            yaw, pitch = bearing(ray)
            self.assertLess(abs(yaw), 50)
            self.assertLess(abs(pitch), 40)

    def test_no_undefined_sight_lines(self):
        for target in ((0, 0, 0), (.032, 0, 0), (-.032, 0, 0)):
            with self.assertRaises(ValueError):
                Gaze().look(0, target).sample(0)


class TrackingTests(unittest.TestCase):
    @staticmethod
    def ramp(t):
        return mark(20 * min(t, 1))

    def test_same_world_pursuit_with_and_without_head_motion(self):
        mobile = Gaze().track(0, self.ramp).sample(1.7, 240)
        still = Gaze().track(0, self.ramp, follow=0).sample(1.7, 240)
        jumps = [p for p in mobile if p.saccade == 'catch-up']
        self.assertTrue(any(.1 < p.time < .3 for p in jumps))
        self.assertTrue(any(1 < p.time < 1.3 for p in jumps))
        self.assertGreater(head_yaw(mobile[240]), 5)
        for a, b in zip(mobile, still):
            self.assertAlmostEqual(head_yaw(b), 0)
            self.assertEqual(a.saccade, b.saccade)
            self.assertAlmostEqual(world_yaw(a), world_yaw(b), delta=.01)
        for p in (mobile[-1], still[-1]):
            self.assertLess(max(p.errors()), 1e-8)

    def test_head_recruitment_depends_on_orbital_position(self):
        displacements = []
        for initial in (10, 0, -10):
            p = Gaze(initial=(initial, 0)).track(0, self.ramp).sample(.5)[-1]
            displacements.append(head_yaw(p) - initial)
            self.assertAlmostEqual(world_yaw(p), 10, delta=.3)
        self.assertTrue(displacements[0] < displacements[1] < displacements[2])

    def test_deterministic_at_shared_frame_times(self):
        g = Gaze(neck=(0, .08, .13)).track(0, self.ramp).look(1.237, mark(-10, 7))
        self.assertEqual(g.sample(2, 24), g.sample(2, 240)[::10])


class AlignmentTests(unittest.TestCase):
    def test_repeating_the_current_eye_is_a_no_op(self):
        g = Gaze(strabismus=Strabismus('exo', 12)).look(0, mark())
        reference = g.switch(.2, 'right').sample(1, 120)
        self.assertEqual(g.switch(.5, 'right').sample(1, 120), reference)

    def test_switch_moves_both_eyes_while_the_target_holds(self):
        for kind, sign in (('exo', 1), ('eso', -1)):
            target = (0, .5, 0)
            g = Gaze(strabismus=Strabismus(kind, 12)).look(0, target)
            poses = g.switch(.25, 'right').switch(.6, 'left').sample(.8, 240)
            first, second, final = poses[0], poses[120], poses[-1]
            self.assertTrue(any(p.saccade == 'switch' for p in poses))
            for p in poses:
                self.assertEqual(p.target, target)
                self.assertEqual(p.head, first.head)
                self.assertAlmostEqual(p.vergence, first.vergence)
            self.assertEqual([p.fixating for p in (first, second, final)], ['left', 'right', 'left'])
            self.assertLess(first.errors()[0], 1e-8)
            self.assertLess(second.errors()[1], 1e-8)
            self.assertLess(final.errors()[0], 1e-8)
            for side in ('left', 'right'):
                delta = bearing(getattr(second, side))[0] - bearing(getattr(first, side))[0]
                self.assertAlmostEqual(delta, -sign * 12)

    def test_pattern_signs_relative_to_geometric_vergence(self):
        def compare(config):
            g = Gaze(follow=0, strabismus=config)
            poses = g.look(0, mark(0, 25)).look(.25, mark(0, -25)).sample(1)
            return poses[0], poses[-1]

        reference = compare(None)
        for kind, primary in (('exo', 12), ('eso', -12)):
            for pattern, sign in (('A', -1), ('V', 1)):
                config = Strabismus(kind, 12, pattern, spread=16, fixating='right')
                up, down = compare(config)
                self.assertAlmostEqual(reference[0].vergence - up.vergence, primary + sign*8, delta=.01)
                self.assertAlmostEqual(reference[1].vergence - down.vergence, primary - sign*8, delta=.01)
                for p in (up, down):
                    self.assertLess(p.errors()[1], 1e-8)

    def test_custom_curve_with_moving_head_and_switch(self):
        config = Strabismus('exo', 0, curve=((-25, 15), (0, 9), (25, -3)))
        g = Gaze(head=moving_head, strabismus=config).look(0, (0, 2, 0))
        poses = g.switch(.4, 'right').sample(1, 30000/1001)
        for p in poses:
            if p.fixating != 'switching':
                self.assertLess(p.errors()[int(p.fixating == 'right')], 1e-8)
        self.assertAlmostEqual(config.deviation(-30), 15)
        self.assertAlmostEqual(config.deviation(12.5), 3)
        self.assertAlmostEqual(config.deviation(30), -3)
