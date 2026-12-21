# When a mounting-hole error moves an entire grid

**Question.** Can an agent reconstruct the same part when the drawing locates its first square from a mounting hole instead of the outside edges?

Gemini 4 Hydrogen High passed two of five drawings in each condition. Which parts passed changed. Fork passed only from the edges, Comb only from the hole. The clearest difference appeared in two failed Saddle submissions. Both misplaced the same mounting holes, but only one propagated that error to the square grid.

**Scope.** These ten scored submissions include two authorized retries. The [frozen protocol](../datumbench/EXPERIMENT.md) prohibited replacements. The original series remains incomplete and has no primary estimate. All contrasts below describe the continuation.

![Five paired outcomes and scored center counts](figures/pairs.png)

## What the terminal reward hides

The Saddle drawing puts its lower hole row 13 mm above the base and its upper row another 141 mm up. Both submissions used Y = 141 mm for the upper holes, which should have been at 154 mm.

| Measurement | [Saddle · edge](figures/02.png) | [Saddle · hole](figures/07.png) |
|---|---:|---:|
| Required first square Y | 166 − 33 = 133 | 154 − 21 = 133 |
| Submitted first square Y | 133 | 120 |
| Correct centers before validity checks | 23/23 | 0/23 |
| Scored centers | 0/23 | 0/23 |
| Reward | 0 | 0 |

In the edge submission, two upper holes cut into squares. In the hole submission, the first square remained 21 mm below the misplaced hole and every square moved down 13 mm. A bottom square then intersected a lower mounting hole. Both submissions violated the requirement for disjoint openings.

![Saddle hole submission with all square openings displaced downward](figures/07.png)

An evaluator can use this pair to distinguish an incorrect anchor from an incorrect pitch. A policy that checks the first center against a second dimension before copying a row could be evaluated against these trajectories. No policy was trained here.

## Trial evidence

Each trial links to its input, final render, absolute overlay and detail view. Coordinates are millimetres from the lower-left envelope. Errors below are measured from submitted entities. They do not establish how the model read the image.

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

## Results and uncertainty

| Measure | Edge | Hole | Hole minus edge |
|---|---:|---:|---:|
| Strict passes | 2/5 | 2/5 | 0 percentage points |
| Invalid parts | 1/5 | 2/5 | +20 points |
| Mean scored square-center recall | 77.69% | 40.00% | −37.69 points |
| Mean raw center recall, exploratory | 97.69% | 40.00% | −57.69 points |

Each part has equal weight. A center matches once within 0.05 mm Euclidean distance, independently of size. Invalid or truncated parts receive zero scored recall. The exploratory row instead counts the rectangle centers in the DXF before the validity check. Only trial 2 changes. Fork and Yoke account for the entire scored recall gap.

The Wilson 95% interval for 2/5 is about 12–77% in either condition, an illustration of small-sample uncertainty. These five reviewed designs were selected during development. They are paired observations with one scored attempt per image. They cannot establish a population effect, run-to-run variance or a ranking of models. Changing the reference also changes the local dimension marks.

### Geometry and resource use

For the seven valid parts, units, absolute origin, envelope size and outer profile all passed. Each passing submission had opening precision and recall of 100% and zero center displacement. The other valid submissions had equal numbers of missing and extra openings, so precision equaled recall.

| Trial | Matched openings | Missing / extra | Mean / max displacement |
|---|---:|---:|---:|
| 01 | 7/28 | 21 / 21 | 1.50 / 2 mm |
| 04 | 25/29 | 4 / 4 | 1.52 / 11 mm |
| 10 | 31/34 | 3 / 3 | 0.15 / 3 mm |

Displacement uses the nearest submitted center of the same class for each expected opening. The strict grader reported no distances for invalid parts. See [full scores](scores.json) for per-class errors and [trial accounting](trials.csv) for all denominators.

The ten scored sessions used **31 replies, 560 operations, 10 renders, 1,174,633 reported tokens and 1,348.32 session seconds** summed from rounded rows. No malformed replies or rejected operations occurred. These totals exclude the two interrupted attempts. Timing and usage come from the original records and cannot be measured by offline replay.

## Method

Each pair uses one DXF and two 4680 × 2880 PNGs. A seeded shuffle placed partners five slots apart and alternated conditions. Each image started a new session with Hydrogen High over agy 1.6.1 ACP. The agent received an inline PNG and structured CAD operations, with external file, shell, URL and MCP access denied. Application-level controls do not guarantee OS isolation or reveal provider-side resizing.

The agent could modify and render a persistent document for up to 60 replies, 300 attempted operations and 32 operations per batch. Only explicit submission earned credit. The [grader](../datumbench/development.py) checked millimetres, closed topology, origin, envelope, profile, arcs and one-to-one opening matches. It normalized only the reference. Tolerance was 0.05 mm inclusive with 1e-9 mm numerical slack. Curve approximation and sampling can affect boundary cases.

**Checks.** A separate [manual transcription test](../tests/test_panels.py) reconstructed all ten sheets through public actions. The six failed PNGs matched the recorded requests byte for byte. Inspection found no discrepancy with reference geometry. On a separate 46-case Fluxpad regression matrix, the strict grader accepted 12/12 valid cases and rejected 34/34 defects. The comparison approximation accepted six defects and rejected four valid cases. These development tests do not estimate unseen error rates.

**Prior work.** [TechDraw AI](https://techdrawai.com/blog/connect-gemini-4-argon-to-autocad) reported one successful Hydrogen reconstruction in three attempts on a Fluxpad plate. Our [separate pilot](../docs/pilot.md) likewise scored 1/3 under an approximate comparison rule and 0/3 under strict grading. The published setup used default API thinking and AutoCAD-style tools. This environment uses High effort, explicit JSON actions, document renders and its own budgets and verifier. The pilot and controlled study answer different questions.

## Reproduce

Follow the [root instructions](../README.md#replay-all-ten-submissions). The [action files](actions) contain one JSON action or batch per reply. Replay checks the [frozen inputs and sources](../datumbench/protocol-controlled-v1.json), entity checksums, terminal state, operation counts and scores. The private audit also checked original ACP requests, responses and saved DXFs. Provider records and account data are excluded from this release.
