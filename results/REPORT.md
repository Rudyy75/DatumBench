# How a 13 mm error spread across a CAD drawing

We gave Gemini 4 Hydrogen High two drawings of the same cable saddle. In both attempts it placed the upper mounting holes 13 mm too low. In one attempt every square opening was in the right place. In the other, all 23 squares moved with the holes.

The difference between the drawings was where the dimensions for the first square started. One used the outside edges of the part. The other used the center of the upper-left mounting hole. That starting point is called a *datum*.

## Reading the two submissions

The drawing gives 141 mm between the mounting rows. The lower row sits 13 mm above the base, so the upper row belongs at 154 mm. Both submissions used 141 mm as the upper row’s height.

| Measurement | [Saddle · edge](figures/02.png) | [Saddle · hole](figures/07.png) |
|---|---:|---:|
| Required first square Y | 166 − 33 = 133 | 154 − 21 = 133 |
| Submitted first square Y | 133 | 120 |
| Correct centers before validity checks | 23/23 | 0/23 |
| Scored centers | 0/23 | 0/23 |
| Reward | 0 | 0 |

In the edge submission, two upper holes cut into squares. In the hole submission, the first square remained 21 mm below the misplaced hole and every square moved down 13 mm. A bottom square then intersected a lower mounting hole. Both submissions violated the requirement for disjoint openings.

![Saddle hole submission with all square openings displaced downward](figures/07.png)

The submitted coordinates tell us where the error spread. They cannot tell us whether the model missed the lower dimension, misread the arrows or made an arithmetic error.

## Across five designs

We tested five parts this way. Each pair shared one reference DXF. The drawings differed only in the values and dimension marks locating the first square.

Two sessions ended in infrastructure failures. We kept those records and reran the affected slots with approval. The [original protocol](../datumbench/EXPERIMENT.md) ruled out replacements, so the planned series remains incomplete. The results below describe the ten scored submissions, including the retries.

![Outcomes by part and reference point](figures/pairs.png)

| Measure | Edge | Hole | Hole minus edge |
|---|---:|---:|---:|
| Strict passes | 2/5 | 2/5 | 0 percentage points |
| Invalid parts | 1/5 | 2/5 | +20 points |
| Mean scored square-center recall | 77.69% | 40.00% | −37.69 points |
| Mean raw center recall, exploratory | 97.69% | 40.00% | −57.69 points |

Fork passed only with edge dimensions. Comb passed only with hole dimensions. Pendant passed both ways. Saddle and Yoke failed both ways. With five pairs and a single scored attempt per drawing, we cannot tell whether these differences would recur. For scale, the Wilson 95% interval for either pass rate is roughly 12% to 77%.

### Why there are two center scores

For each drawing we counted the expected square centers that had a unique match within 0.05 mm. We then averaged the five fractions in each condition. The planned score gives invalid parts zero credit. That masks the difference between the two Saddle attempts.

For a second, exploratory calculation we counted centers even when openings intersected. Only Saddle’s edge score changed, from 0/23 to 23/23. The two measures answer different questions. A designer checking whether the part is usable needs the strict result. Someone debugging the agent also needs to know which features landed in the right place.

## All ten submissions

Follow a trial number to compare the drawing, submitted part and overlay. All distances are in millimetres.

| Trial | Drawing | Reward | Scored centers | Difference from reference |
|---|---|---:|---:|---|
| [01](figures/01.png) | Fork / hole | 0 | 0/21 | First X was 31.5 instead of 12 + 21.5 = 33.5. All squares shifted 2 left. |
| [02](figures/02.png) | Saddle / edge | 0 | 0/23 | Three upper holes 13 low. Two intersected squares. |
| [03](figures/03.png) | Pendant / hole | 1 | 19/19 | Within tolerance. Retry after a post-session quota lookup timed out. |
| [04](figures/04.png) | Comb / edge | 0 | 22/22 | Four upper holes at 130 instead of 11 + 130 = 141. |
| [05](figures/05.png) | Yoke / hole | 0 | 0/26 | First Y was 139 instead of 148 − 21 = 127. All squares 12 high. Two hit holes and one clipped the U-slot. Retry after an ACP timeout. |
| [06](figures/06.png) | Fork / edge | 1 | 21/21 | Within tolerance. |
| [07](figures/07.png) | Saddle / hole | 0 | 0/23 | Upper holes and all squares 13 low. One square intersected a lower hole. |
| [08](figures/08.png) | Pendant / edge | 1 | 19/19 | Within tolerance. |
| [09](figures/09.png) | Comb / hole | 1 | 22/22 | Within tolerance. |
| [10](figures/10.png) | Yoke / edge | 0 | 23/26 | Row S3 had X errors of −0.5, −3 and +1.5. All other rows matched. |

Three failures used the mounting-row spacing as the upper Y coordinate, two shifted only the square grid, and one changed individual pitches. For trial 10 the expected pitches were 23, 25, 24.5, 22, 25. The submitted sequence was 23, 24.5, 22, 25, 26.5. All six failed parts preserved their outer profiles and square sizes. Correcting only the listed offsets on temporary copies yielded six strict passes. Original scores stand.

## Geometry and run costs

For the seven valid parts, units, absolute origin, envelope size and outer profile all passed. Each passing submission had opening precision and recall of 100% and zero center displacement. The other valid submissions had equal numbers of missing and extra openings, so precision equaled recall.

| Trial | Matched openings | Missing / extra | Mean / max displacement |
|---|---:|---:|---:|
| 01 | 7/28 | 21 / 21 | 1.50 / 2 mm |
| 04 | 25/29 | 4 / 4 | 1.52 / 11 mm |
| 10 | 31/34 | 3 / 3 | 0.15 / 3 mm |

Displacement uses the nearest submitted center of the same class for each expected opening. The strict grader reported no distances for invalid parts. See [full scores](scores.json) for per-class errors and [trial accounting](trials.csv) for all denominators.

The ten scored sessions used **31 replies, 560 operations, 10 renders, 1,174,633 reported tokens and 1,348.32 session seconds** summed from rounded rows. No malformed replies or rejected operations occurred. These totals exclude the two interrupted attempts. Timing and usage come from the original records and cannot be measured by offline replay.

## How we ran the study

Each session started with a 4680 × 2880 PNG and an empty CAD document. We used agy 1.6.1 over ACP with Hydrogen High. The agent could draw, edit, inspect and render the document. We denied file, shell, URL and MCP requests at the application level. We could verify the PNG sent to the provider, but not how the provider resized it.

We shuffled the designs once, alternated conditions and separated each pair by five slots. Each session allowed 60 replies and 300 operations in batches of up to 32. Only an explicit submission could earn a reward.

The [grader](../datumbench/development.py) moves the reference origin to the lower-left corner and leaves the submission where the agent drew it. It checks units, closed contours, profile, arcs and every opening. The tolerance is 0.05 mm inclusive, with 1e-9 mm of numerical slack. The grader approximates curves with line segments, which can affect borderline cases.

We [reconstructed all ten sheets](../docs/DEVELOPMENT.md) from their visible dimensions. For each failure we also compared the PNG in the recorded request with the original and checked the dimensions against the DXF. We found no mismatch. The [Fluxpad regression tests](../docs/pilot.md) cover 46 additional cases on a separate design.

## Reproduce

Follow the [root instructions](../README.md#replay-the-ten-submissions). The [action files](actions) contain one JSON action or batch per reply. Replay checks the [frozen inputs and sources](../datumbench/protocol-controlled-v1.json), entity checksums, terminal state, operation counts and scores. The private audit also checked original ACP requests, responses and saved DXFs. Provider records and account data are excluded from this release.
