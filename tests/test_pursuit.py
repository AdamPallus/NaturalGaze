"""Behavioral checks on synthetic angular trajectories."""

import math
import unittest

from naturalgaze.pursuit import Pursuit, _predicted_miss


class PursuitTests(unittest.TestCase):
    def test_stationary_and_slow_targets_need_no_corrections(self):
        p = Pursuit()
        for _ in range(480):
            self.assertEqual(p.step(1 / 480, (0, 0)), (0, 0))
        for i in range(1, 481):
            gaze = p.step(1 / 480, (0, 5 * i / 480))
        self.assertAlmostEqual(gaze[1], 5, delta=0.2)
        self.assertEqual(p.count, 0)

    def test_ramp_onset_and_corrective_pulse_across_sample_rates(self):
        for hz in (240, 480, 960):
            with self.subTest(hz=hz):
                p = Pursuit()
                onset = None
                pulses = []
                last_x = 0.0
                for i in range(1, hz + 1):
                    t = i / hz
                    x, y = p.step(1 / hz, (20 * t, 0))
                    if x and onset is None:
                        onset = t
                    self.assertEqual(y, 0)
                    vx = p.saccade_velocity[0]
                    self.assertAlmostEqual((x - last_x) * hz, p.velocity[0] + vx)
                    last_x = x
                    if p.saccading:
                        pulses.append((t, vx))
                        self.assertGreater(p.velocity[0], 15)
                    else:
                        self.assertEqual(vx, 0)
                self.assertTrue(0.08 <= onset <= 0.10)
                self.assertEqual(p.count, 1)
                self.assertTrue(0.15 < pulses[0][0] < 0.22)
                self.assertGreater(max(v for _, v in pulses), 100)
                self.assertTrue(0.020 < len(pulses) / hz < 0.040)
                self.assertAlmostEqual(p.velocity[0], 20, delta=0.5)
                self.assertAlmostEqual(x, 20, delta=0.2)

    def test_crossing_prediction_checks_both_axes(self):
        # A horizontal crossing in 160 ms would still miss by 3° vertically.
        self.assertEqual(_predicted_miss(8, -50), 0j)
        self.assertGreater(abs(_predicted_miss(8 + 3j, -50)), 2.9)
        self.assertGreater(abs(_predicted_miss(8, 50)), 8)

    def test_step_ramp_dissociates_catch_up_and_smooth_response(self):
        toward, away = Pursuit(), Pursuit()
        for i in range(1, 91):
            ramp = 20 * i / 480
            toward.step(1 / 480, (ramp - 3, 0))
            away.step(1 / 480, (ramp + 3, 0))
        self.assertEqual(toward.count, 0)
        self.assertEqual(away.count, 1)
        self.assertAlmostEqual(toward.velocity[0], away.velocity[0], delta=1)

    def test_diagonal_motion_and_stop(self):
        p = Pursuit()
        backward = False
        for i in range(1, 769):
            s = min(1, i / 480)
            gaze = p.step(1 / 480, (-30 * s, 40 * s))
            self.assertAlmostEqual(4 * gaze[0], -3 * gaze[1])
            self.assertAlmostEqual(4 * p.saccade_velocity[0], -3 * p.saccade_velocity[1])
            if i > 480 and p.saccade_velocity[0] > 0:
                backward = True
        self.assertTrue(backward)
        self.assertEqual(gaze, (-30, 40))
        self.assertEqual(p.velocity, (0, 0))
        self.assertFalse(p.saccading)

    def test_predicts_moderate_curvature_without_repeated_jumps(self):
        p = Pursuit()
        for i in range(1, 961):
            phase = math.pi * i / 480
            target = (10 * math.sin(phase), 10 * (1 - math.cos(phase)))
            gaze = p.step(1 / 480, target)
            if i > 240:
                self.assertLess(math.dist(gaze, target), 1.3)
        self.assertEqual(p.count, 1)

    def test_fast_motion_needs_repeated_discrete_corrections(self):
        p = Pursuit()
        starts = []
        for i in range(1, 481):
            p.step(1 / 480, (80 * i / 480, 0))
            if p.count > len(starts):
                starts.append(i / 480)
            self.assertLessEqual(math.hypot(*p.velocity), 55.001)
        self.assertGreater(len(starts), 2)
        self.assertTrue(all(b - a > 0.14 for a, b in zip(starts, starts[1:])))

    def test_invalid_inputs_do_not_poison_state(self):
        p = Pursuit()
        for dt, target in [(0, (0, 0)), (-1, (0, 0)), (math.nan, (0, 0)),
                           (0.002, (math.inf, 1)), (0.002, (1,))]:
            with self.assertRaises(ValueError):
                p.step(dt, target)
        self.assertEqual(p.step(1 / 480, (0, 0)), (0, 0))
