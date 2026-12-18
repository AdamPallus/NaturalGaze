# Binocular depth changes

Use one `Vergence` instance per character. Supply the desired horizontal
separation of the two sight lines in degrees, positive for convergence. Give
it the new target's demand as soon as the look begins. Interpolating the input
over the whole look would delay the response twice. A depth change can begin
before, during or after a saccade. Only their overlap boosts the response.

## Keeping both eyes on a mark

Head motion alone can change the required vergence at a nearby target.
For the current world target, calculate demand at both the old and new head
poses. Pass the new value as `demand` and the difference as `compensation`.
Using the same target at both poses keeps a target jump out of compensation.
This moves an established fixation with the head, while preserving any
unfinished depth adjustment. Pass only the saccadic part of ocular velocity
in degrees per second. During smooth pursuit or vestibular compensation,
set `saccading=False`.

## What the evidence constrains

| Evidence | Choice in this implementation |
| --- | --- |
| [Maxwell & King, 1992](https://pubmed.ncbi.nlm.nih.gov/1432082/) | Macaque peak speed slopes for symmetric convergence and divergence set the two time scales. Their combined shifts provide a speed check. |
| [Busettini & Mays, 2005](https://pubmed.ncbi.nlm.nih.gov/15917314/) | A fast component scales with the remaining depth error and a weighted saccadic burst. A late saccade has less error left to correct. |
| [Pallus, Walton & Mustari, 2018](https://doi.org/10.1152/jn.00193.2017) and [Quinet et al., 2020](https://doi.org/10.1073/pnas.2015318117) | Separate slow and saccade-associated responses. Quinet and colleagues reported neurons selective for disjunctive saccades. The animation uses no neuronal simulation. |
| [van Leeuwen et al., 1998](https://pubmed.ncbi.nlm.nih.gov/10211386/) | Both axes can facilitate vergence. Horizontal speed carries more weight. |
| [Zee, Fitzgibbon & Optican, 1992](https://pubmed.ncbi.nlm.nih.gov/1479435/) | Even at constant vergence demand, a horizontal or upward saccade can briefly diverge and a downward one can converge. |

## Animation equations

For depth error **E**, slow velocity **u** and constant demand over one
interval, the state follows

```
dE/dt = −u − bE
du/dt = ω²E − (2ω + b)u
```

At zero burst this is a critically damped step with peak speed
`amplitude × ω / exp(1)`. Choose ω to give 7.9°/s per degree of
convergence and 5.7°/s per degree of divergence. A burst contracts both
the error and the stored velocity so the slow movement resumes at reduced
speed. The solver integrates each constant interval analytically and locks
the final fraction of a degree below 0.001° error and 0.02°/s slow speed.

The remaining constants are animation choices. During a saccade, for
horizontal and upward speeds **h** and **v**, the burst rate is
`b = B × tanh(hypot(h, 0.42 v) / 280)` with B of 24/s for convergence
and 21/s for divergence. A separate output offset of
`−0.9° × x × abs(x) / (1 + x²)`, where `x = (abs(h) + 0.32 v) / 480`,
returns to zero at saccade offset. Keeping it outside the depth state
prevents a transient alignment change from masquerading as a new goal.

## Scale check

With a synthetic 80 ms minimum-jerk horizontal saccade of 20° starting at
the onset of a 16° depth change, [the 480 Hz test](../tests/test_vergence.py)
gives these peak speeds in degrees per second.

| Movement | Depth alone | With saccade | Combined range in Maxwell & King |
| --- | ---: | ---: | ---: |
| Convergence | 126 | 292 | 257–340 |
| Divergence | 91 | 286 | 242–315 |

For constant depth demand the same saccade produces 0.44° of transient
divergence. These values check a chosen animation profile against published
magnitudes. Individual timing, waveform and human generalization remain
approximations.
