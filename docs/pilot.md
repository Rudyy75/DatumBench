# Fluxpad mounting plate

Before building the five paired tasks, we gave Gemini 4 Hydrogen High the same keyboard plate drawing three times. All three attempts matched the 70 × 49 mm envelope and six mounting holes. None reproduced the recess, corner radii and rounded opening. The sheet leaves those features underdimensioned, so we used fully dimensioned drawings for the [main study](../results/REPORT.md).

## What changed between attempts

| Trial | Correct square centers | Approximate check | Strict reward | Maximum square center error (mm) | Turns | CAD operations | Renders | Reported tokens | Seconds |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4/4 | Fail | 0 | 0 | 3 | 38 | 1 | 118,613 | 136.4 |
| 2 | 0/4 | Fail | 0 | 3.400 | 5 | 72 | 2 | 362,634 | 273.8 |
| 3 | 4/4 | Pass | 0 | 0 | 5 | 66 | 2 | 247,907 | 185.3 |

In trial 2 the top squares sat 3.25 mm low and the bottom squares 2.25 mm low. The vertical pitch came out at 18 mm instead of 19 mm. The left column also sat 1 mm too far left.

The approximate check counts openings by their bounding boxes. In trial 1 it treated a rounded 14 × 14 mm opening as a fifth square. The center counts above use the actual contours. All three sessions replayed under the [pilot protocol](../datumbench/protocol-acp-v2.json).

## Optional regression fixtures

From [Fluxpad at the pinned revision](https://github.com/sssata/fluxpad/tree/8b2e752136033a81b9da01566e2e36ccafb966d6/CAD), copy `DWG Export/302_PLATE.PDF` and `EE Export/302_PLATE.DXF` into `assets/fluxpad/` at the repository root. Run the README test command. The tests verify both file hashes. The files are excluded from this repository because the drawing carries a proprietary notice.

The pilot sheet leaves the recess, radii and rounded opening underdimensioned. The title block says inches despite the millimetre DXF. This motivated the separate, fully dimensioned panel family. Do not pool the pilot and panel results.

## Grader regression tests

We made 46 variations of the plate to check which defects each grader catches. These cases were used during development.

| Track | Valid accepted | Defects rejected | False accepts | False rejects |
|---|---:|---:|---:|---:|
| Strict | 12/12 | 34/34 | 0 | 0 |
| Approximate check | 8/12 | 28/34 | 6 | 4 |

The four boundary disagreements come from the comparison track's exclusive 0.05 mm threshold. Six engineering defects passed comparison because its checks omit units, absolute translation, precise cutout size, a missing rounded opening, a chamfer replacing an arc and a wrong arc sweep. Separate tests cover malformed bytes, reconnected vertices, matching collisions, curved polylines and create/delete cycles.
