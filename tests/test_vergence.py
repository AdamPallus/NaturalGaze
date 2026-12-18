import math
import unittest

from naturalgaze.vergence import Vergence


def trace(step, yaw=0, pitch=0, *, rate=480, delay=0.0):
    """1 s of binocular motion, optionally with an 80 ms minimum-jerk saccade."""
    initial = 17.0 if step <= 0 else 1.0
    state = Vergence(initial)
    out = [state.angle]
    for tick in range(rate):
        t = ((tick + 0.5) / rate - delay) / 0.080
        saccading = 0 < t < 1 and bool(yaw or pitch)
        speed = 30 * t**2 * (1 - t)**2 / 0.080 if saccading else 0.0
        out.append(state.step(1 / rate, initial + step, yaw * speed, pitch * speed,
                              saccading=saccading))
    return out


def peak(angles, rate=480):
    return rate * max(abs(a - b) for a, b in zip(angles, angles[1:]))


class VergenceTests(unittest.TestCase):
    def test_symmetric_steps_match_macaque_peak_speed_slopes(self):
        for amplitude in (2, 8, 16, -2, -8, -16):
            with self.subTest(amplitude=amplitude):
                angles = trace(amplitude)
                slope = 7.9 if amplitude > 0 else 5.7
                self.assertAlmostEqual(peak(angles) / abs(amplitude), slope, delta=0.01)
                self.assertTrue(all((b - a) * amplitude >= 0
                                    for a, b in zip(angles, angles[1:])))
                self.assertEqual(angles[-1], angles[0] + amplitude)

    def test_combined_shifts_match_published_speed_ranges(self):
        # Maxwell & King (1992), 16° vergence + 20° version. The duration
        # and velocity profile of the version pulse here are synthetic.
        for step, low, high in ((16, 257, 340), (-16, 242, 315)):
            horizontal = trace(step, yaw=20)
            self.assertTrue(low <= peak(horizontal) <= high)
            self.assertEqual(horizontal, trace(step, yaw=-20))
            for pitch in (20, -20):
                vertical = trace(step, pitch=pitch)
                self.assertGreater(peak(vertical), peak(trace(step)))
                self.assertLess(peak(vertical), peak(horizontal))
                self.assertEqual(vertical[-1], horizontal[-1])
                self.assertEqual(horizontal[-1], horizontal[0] + step)

    def test_saccade_partway_through_depth_change_uses_remaining_error(self):
        slow = trace(8)
        delayed = trace(8, yaw=20, delay=0.125)
        self.assertEqual(slow[:61], delayed[:61])
        self.assertGreater(delayed[100], slow[100])
        self.assertLess(peak(delayed[60:]), peak(trace(8, yaw=20)))
        self.assertEqual(delayed[-1], slow[-1])

    def test_same_depth_transient_is_reversible(self):
        horizontal = trace(0, yaw=20)
        up, down = trace(0, pitch=20), trace(0, pitch=-20)
        self.assertLess(min(horizontal), 17)
        self.assertLess(min(up), 17)
        self.assertGreater(max(down), 17)
        for angles in (horizontal, up, down):
            self.assertLess(max(abs(a - 17) for a in angles), 1)
            self.assertEqual(angles[40:], [17] * (len(angles) - 40))

    def test_head_motion_never_breaks_an_established_fixation(self):
        state = Vergence(12)
        previous = state.angle
        for tick in range(1, 961):
            demand = 12 + 5 * math.sin(tick / 85)
            # Even high compensatory speeds must not elicit a transient.
            angle = state.step(1 / 480, demand, 380, -190, saccading=False,
                               compensation=demand - previous)
            self.assertEqual(angle, demand)
            previous = demand

    def test_residual_depth_response_independent_of_head_motion(self):
        stationary, moving = Vergence(3), Vergence(3)
        previous = 0
        for tick in range(480):
            head = math.sin(tick / 32)
            target = 5 + 3 * math.cos(tick / 52)
            a = stationary.step(1 / 480, target, 0, 0, saccading=False)
            b = moving.step(1 / 480, target + head, 0, 0, saccading=False,
                            compensation=head - previous)
            self.assertAlmostEqual(b - a, head, places=10)
            previous = head

    def test_temporal_resolution(self):
        a = trace(16, yaw=20, pitch=-5)
        b = trace(16, yaw=20, pitch=-5, rate=960)[::2]
        self.assertLess(max(abs(x - y) for x, y in zip(a, b)), 0.02)

    def test_rejects_invalid_inputs_without_damaging_state(self):
        with self.assertRaises(ValueError):
            Vergence(math.inf)
        state = Vergence(3)
        for dt, demand in ((-1, 4), (0, 4), (math.nan, 4), (0.1, math.inf)):
            with self.assertRaises(ValueError):
                state.step(dt, demand, 0, 0, saccading=False)
        self.assertEqual(state.step(1 / 480, 3, 0, 0, saccading=False), 3)
