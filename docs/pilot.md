# Fluxpad pilot

Independent replication inspired by [TechDraw AI](https://techdrawai.com/blog/connect-gemini-4-argon-to-autocad). Three Hydrogen High submissions completed under the [frozen ACP protocol](../datumbench/protocol-acp-v2.json). All three replayed successfully.

## Did the square placement failure recur?

Yes, in trial 2. The top row was 3.25 mm low and the bottom row was 2.25 mm low. Vertical pitch was 18 mm instead of 19 mm. This matches the vertical error TechDraw AI reported in two of three Hydrogen attempts. Our second trial also placed the left column 1 mm too far left, giving 20 mm horizontal pitch. The model reported aligning that column to the middle mounting holes. The observed offsets alone cannot establish why it chose the vertical positions.

| Trial | Correct square centers | Track A | Strict reward | Maximum square center error (mm) | Turns | CAD operations | Renders | Reported tokens | Seconds |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4/4 | Fail | 0 | 0 | 3 | 38 | 1 | 118,613 | 136.4 |
| 2 | 0/4 | Fail | 0 | 3.400 | 5 | 72 | 2 | 362,634 | 273.8 |
| 3 | 4/4 | Pass | 0 | 0 | 5 | 66 | 2 | 247,907 | 185.3 |

All three matched the 70 × 49 mm envelope, origin, millimetre units, six holes and four 14 mm square sizes. All missed the recess, outer corner radii and rounded opening. These are underdimensioned on the sheet. The strict results alone cannot isolate a reasoning failure. There were no malformed replies, rejected operations or infrastructure exclusions in these three trials. The earlier MCP incident is separate.

Track A passed 1/3 (33%, Wilson 95% interval 6–79%). Strict passed 0/3 (0%, 0–56%). Direct square placement was correct in 2/3 (67%, 21–94%). Track A counted trial 1's rounded opening as a fifth square candidate because its bounds were 14 × 14 mm. The frozen score stands. The separate placement diagnostic identifies axis-aligned square contours by their actual shape, then matches the four centers one-to-one by minimum total distance without shifting the submission. Across twelve squares, mean center error was 0.947 mm. This is a small pilot on one drawing with different inference settings from the publication.


## Optional regression fixtures

From [Fluxpad at the pinned revision](https://github.com/sssata/fluxpad/tree/8b2e752136033a81b9da01566e2e36ccafb966d6/CAD), copy `DWG Export/302_PLATE.PDF` and `EE Export/302_PLATE.DXF` into `assets/fluxpad/` at the repository root. Run the README test command. The tests verify both file hashes. The files are excluded from this repository because the drawing carries a proprietary notice.

The pilot sheet leaves the recess, radii and rounded opening underdimensioned. The title block says inches despite the millimetre DXF. This motivated the separate, fully dimensioned panel family. Do not pool the pilot and panel results.

## Grading

Registration accepts a one-based page and optional crop in page points. The evaluator keeps the original paths and hashes. Review the drawing manually before admission. The example defaults to 60 turns, 300 attempted operations, 32 per batch, 0.05 mm tolerance and R2013 millimetres. The task version and SHA-256 hashes identify the inputs. Use Environment.reset(task_folder), step(action_or_list), render() and close(). The second reset return value and final step info are private.

The environment accepts JSON-shaped Python dictionaries with an action key. Oversized batches are rejected and charged in full up to the remaining budget. Empty batches cost one operation. Individual errors allow later operations to proceed. Only submit earns a terminal score. Saved work at truncation earns zero. Copy artifacts before reset or close. The privileged policy uses the reference and achieved 1.0 in 47 operations across two batches. It establishes expressiveness only.

The strict prototype translates only the reference. It checks clean closed geometry, units, origin, size, outer and internal contour distances, one-to-one correspondence and bidirectional arc coverage. Curve flattening targets 0.0002 mm sagitta and endpoints are rounded to eight decimals. Discrete Hausdorff distances and polygonal buffers are approximations. Thresholds are inclusive with 1e-9 mm numerical slack. Opening precision and recall count full matches. An empty prediction has precision one only for an empty target. Empty targets have recall one. Invalid geometry gets zero. Private experimental progress is 1 for success, otherwise 0.5 times opening F1 plus 0.4 for an outer contour within tolerance. It has no training validation.

For holes, both graders use DXF centers and radii, including closed sets of arcs on one supporting circle. The strict check uses center distance plus absolute radius error, the maximum radial boundary displacement. Profile and cutout edges must stay inside each other's tolerance bands. Reported outer distance is a sampled estimate. Nearest-center displacement is measured from each expected opening to the nearest prediction of its class, omitting classes without predictions. It is null if there are no distances. Precision and recall use separate one-to-one matches.

The plate comparison uses relative positions, rounded sizes, independent strict center and radius thresholds and square candidate bounds within 0.5 mm of nominal width and height. It requires parseable closed contours. It can disagree with the published checker on malformed or unconventional geometry.

## Adversarial validation

The 46 labeled cases in test_grade.py use the engineering rule as ground truth. They are deterministic mutations of one design, including an absent artifact. The matrix is a regression suite used while developing the grader. It does not estimate performance on unseen designs or model outputs.

| Track | Valid accepted | Defects rejected | False accepts | False rejects |
|---|---:|---:|---:|---:|
| Strict | 12/12 | 34/34 | 0 | 0 |
| Published comparison approximation | 8/12 | 28/34 | 6 | 4 |

The four boundary disagreements come from the comparison track's exclusive 0.05 mm threshold. Six engineering defects passed comparison because its checks omit units, absolute translation, precise cutout size, a missing rounded opening, a chamfer replacing an arc and a wrong arc sweep. Separate tests cover malformed bytes, reconnected vertices, matching collisions, curved polylines and create/delete cycles.
