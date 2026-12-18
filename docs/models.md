# What the motion model does

Phase 1 targets believable shots. It uses published behavioral constraints,
including macaque data, as animation defaults. Parameters are deterministic.
No experimental traces, weights or private assets ship with the package.
These are synthetic trajectories. They cannot diagnose or predict a person's
eye movements.

## Coordinate contract

All angles are in degrees and time is in seconds. At neutral the midpoint of
the eye pivots is the origin. Unit X points to the character's right, Y forward,
Z up. Positive yaw turns to the character's right, positive pitch goes up and
positive roll drops the right ear. The neutral orientation is WXYZ (1, 0, 0, 0).
Distances use metres. Scale all distances together to retarget a stylized face.

A pose contains the head rotation in the world frame, its eye midpoint, two
head-local optical rays, the world target, and horizontal vergence in degrees.
World and head-local directions are different. Applying a world ray directly
to an already parented eye adds the head turn twice.

The first cue sets an established fixation. Later cue times specify the
intended start of movement. Schedule the cue after any desired reaction time.
The pursuit system has its own response delay. A shot always solves from the
beginning at 480 Hz. Requested output frames are resampled from this
trajectory. Off-grid holds reproject to the exact target. For a different
camera cadence, resample the same plan with the desired fps. Target and head
callbacks must be deterministic functions of global time.

## Stabilization

For head rotation R, midpoint C and interocular distance D, the eye centers
are C + R (±D/2, 0, 0). During a hold the two unit directions are computed
from the target minus each eye center and then transformed by the inverse
of R. Translation, roll and near-target parallax matter. This implements the
visible counterrotation usually associated with the VOR. It assumes ideal
compensation on a held mark and makes no claim about vestibular gain or
neural gating during a shift.

Independent horizontal and vertical angles have safety limits of 48° and
38°. Treat a true `limited` value as a request to turn the body, re-stage
the shot or move the mark. These limits are artistic. Keep targets in the
working field in front of the face. A target behind the head or at a pole
can make azimuth ambiguous. No solver should aim an eye through the skull.

## Coordinated shifts

[Freedman and Sparks (1997)](https://pubmed.ncbi.nlm.nih.gov/9163361/) report
little early head contribution for small horizontal movements with centered
eyes, a roughly 35° asymptote of eye displacement for larger shifts, and
systematic effects of initial eye position on head contribution and latency.
[Freedman (2008)](https://pmc.ncbi.nlm.nih.gov/articles/PMC2605952/) distinguishes
contribution through gaze offset from the complete head movement.
[Freedman's work on oblique shifts](https://doi.org/10.1152/jn.90669.2008)
also motivates coupling the two axes in time.

In [head.py](../src/naturalgaze/head.py), each axis has an initial eccentricity
relative to the impending turn. The horizontal recruitment threshold starts
at 20° and decreases by 0.6° per degree the eyes start toward the new mark.
Excess eye displacement saturates smoothly. Vertical recruitment is weaker.
A separate saturating residual at rest sets how far the head ultimately
turns. Scale the automatic turn with `follow` or supply an arbitrary timed
head path when a specific performance is required.

The baseline duration is 23 ms plus 2.7 ms per degree, a linear main-sequence
approximation discussed in [the main-sequence literature](https://www.mdpi.com/1995-8692/10/3/17).
A quintic progression links the two fixations. A separate head velocity pulse
peaks at 40% of the head turn. We invert its integral to obtain an onset
that places the intended fraction of head travel before gaze arrival. For
large shifts we allow extra time and taper orbital excursion into the
available head movement. These functions and slopes are authored choices.
To measure contribution, subtract head pose **at gaze onset** from head pose
at the end of the shift. A head turn that begins after arrival contributes zero.

## Moving targets and depth

The [pursuit controller](pursuit.md) acts on angular motion in space. A second
head controller integrates a filtered combination of smooth velocity and
position relative to the head. Horizontal velocity has weight 0.68, vertical
velocity 0.48. The eccentricity contribution uses the same relaxed posture
as a turn. This reflects the separation demonstrated by
[Pallus and Freedman (2016)](https://pubmed.ncbi.nlm.nih.gov/26979437/).
Position gain, velocity gain, 85 ms smoothing and the head speed cap are
animation parameters. Tracking assumes a continuous visible target.
An abrupt change of subject should use a new cue.

[Vergence](vergence.md) combines slow depth adjustment with error-dependent
saccadic enhancement. Compute demand from the two finite-distance rays at
the new mark. To isolate the effect of head movement, compare that same
mark at the old and new head poses. Carry this change directly into
alignment. The remaining depth difference drives the slower binocular state.
For oblique movements the solver uses the evolving angular separation to
reconstruct effective depth along the current direction. This keeps the two
elevations continuous when the target distance changes.

## Alternating fixation and patterns

A positive signed deviation is outward relative to the two ideal rays.
During left fixation the right eye takes the deviation. During right fixation
the left eye takes its negative. A `switch` eases between those configurations
over one amplitude-dependent saccade. Both eyes move at a stationary mark.
Changes of viewing eye are deliberately cued. There is no automatic prediction
of suppression, dominance or spontaneous alternation.

`spread` is the difference in signed exodeviation between +25° and −25° of
**eye elevation in the head**, specified as a positive magnitude. A increases
divergence on looking down. V increases divergence on looking up. An esotropic
baseline changes the sign of the primary deviation. A custom signed piecewise
linear curve can replace the pattern. End values hold outside the defined
range. The switch waveform, simulated magnitude and interpolation are artistic
choices. Vertical misalignment, ocular torsion, accommodation, lid rigging,
microsaccades, individual muscle mechanics and automatic selection of objects of
attention are outside this model.

See [Pallus and Walton (2020)](https://pmc.ncbi.nlm.nih.gov/articles/PMC7405765/),
[fixation-switch behavior in strabismic monkeys](https://pmc.ncbi.nlm.nih.gov/articles/PMC3943416/)
and the [A/V pattern definitions](https://www.aao.org/education/disease-review/pattern-strabismus).
The stationary-target example illustrates a directed switch. Its timing was
not fitted to clinical recordings.
