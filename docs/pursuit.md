# Tracking a moving mark

Use one continuous world path per moving subject. Give the subject time to
come to rest inside the same path. A new cue resets pursuit. Use `look` for
a stationary mark, even when the actor turns their head.

```python
from naturalgaze import Gaze, direction

def mark(t):
    # An object 3 m away moves 20° right over a second, then stops abruptly.
    return tuple(3 * x for x in direction(20 * min(t, 1.0)))

poses = Gaze().track(0, mark).sample(1.7, fps=120)
corrections = [p.time for p in poses if p.saccade == "catch-up"]
```

The solver runs at 480 Hz. Sample at 120 Hz or higher when inspecting a pulse.
A short correction can fall entirely between exposures at 24 fps. In the
example the smooth response begins near 92 ms, a catch-up begins near 171 ms,
and the abrupt stop elicits a backward correction. Allow roughly 0.6 s after a
stop to settle. These are synthetic timings.

## How the model works

1. **Track in space.** The signal is yaw and pitch relative to the initial
   line of sight, with yaw unwrapped. The head has its own controller. A turn
   under a stationary line of sight should never trigger a catch-up by itself.
   In [Pallus and Freedman (2016)](https://pubmed.ncbi.nlm.nih.gov/26979437/),
   an initial target step changed head movement while smooth gaze velocity
   remained similar in macaques. Here the first 100 ms of pursuit of a moving
   mark emphasize velocity, then position feedback increases.
2. **Follow smooth changes.** A 90 ms sensory delay precedes acceleration.
   [Ferrera and Lisberger (1995)](https://pubmed.ncbi.nlm.nih.gov/7472499/)
   reported roughly 100 ms latencies for a single target in monkeys.
   The controller extrapolates delayed position and velocity through the delay
   using filtered acceleration, inspired by
   [Brostek et al. (2017)](https://pubmed.ncbi.nlm.nih.gov/28560317/).
   Abrupt velocity steps reset this estimate. Smooth velocity has a 26 ms
   time constant and limits of 55°/s and 500°/s².
3. **Decide whether to correct.** Find the time of closest approach of gaze
   and target, given current position and velocity errors. Suppress corrections
   if they will pass within 1.4° in 40–180 ms. Otherwise require a predicted
   miss of at least 1.4° at a 100 ms horizon for 125 ms. The crossing interval
   and preparation time draw on [de Brouwer et al. (2002)](https://pubmed.ncbi.nlm.nih.gov/11877535/).
   The miss criterion draws on [Nachmani et al. (2020)](https://pubmed.ncbi.nlm.nih.gov/31862791/).
   The first correction waits at least 170 ms after motion onset.
4. **Launch and finish.** Recompute amplitude at launch using the position
   error plus relative velocity times the estimated flight time, as motivated
   by [Daye et al. (2014)](https://pubmed.ncbi.nlm.nih.gov/24424378/) in
   head-free tracking. The animation uses the known current target state as
   the estimate. Add a quintic pulse to continuing smooth motion, using the
   same duration rule as the main shifts from
   [Collewijn et al. (1988)](https://pubmed.ncbi.nlm.nih.gov/3253429/).

Thresholds, gains, saturations and the two-dimensional combination of these
findings are animation choices. The controller assumes a visible mark, treats
the two angular axes equally and has no learning across takes. Near the zenith
or nadir, yaw becomes ill-conditioned. Keep target paths away from these poles.
