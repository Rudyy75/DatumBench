# Checking the drawings against the reference parts

We read the ten PNGs by hand and wrote down the dimensions in [test_panels.py](../tests/test_panels.py). The test builds each part through the agent’s CAD interface before comparing it with the reference. This checks that the drawings contain enough information to reconstruct each part. The same developer made and checked the drawings.

## Five paired tasks

Run `.venv/Scripts/python -m pytest -q tests/test_panels.py` from the repository root. The tests check the PNG hashes, geometry and reward. Each pair has a common reference. The counts below apply to either drawing.

| Part | Squares | Holes | Primitive matches per sheet | Operations including submit | Minimum gap between contours (mm) |
|---|---:|---:|---:|---:|---:|
| Spindle guard | 21 | 7 | 111 | 49 | 8.077 |
| Pendant fascia | 19 | 9 | 106 | 50 | 3.000 |
| Cable saddle | 23 | 6 | 119 | 51 | 2.750 |
| Dual conduit guard | 22 | 7 | 119 | 54 | 4.000 |
| Harness yoke | 26 | 8 | 137 | 60 | 3.000 |

All ten saved constructions earned 1.0 in two batches. Gap measurements use flattened contours. Geometry and hashes have been reviewed during development. Treat each pair as one geometry in any later analysis. No model performance or manufacturing suitability is established.

## Worked example from development

The switch panel below was a separate exercise before the five pairs. [Its test](../tests/test_plate_pair.py) uses the lower-left envelope as the origin, with X right and Y up.

| Constraint read from either sheet | Consequence in mm |
|---|---|
| 180 × 112 envelope, four R6 corners | Quarter-circle centers at X 6 and 174, Y 6 and 106 |
| Top recess starts at 70, width 34, depth 10 | X 70 to 104, floor Y 102 |
| Bottom recess starts at 98, width 24, depth 8 | X 98 to 122, ceiling Y 8 |
| Two R8 semicircles, 2 × 56 from bottom | Inward cuts centered at (0, 56) and (180, 56), endpoints Y 48 and 64 |
| Eight Ø5 holes on a 4 × 2 grid | X chain 12 + 39 + 78 + 39 gives 12, 51, 129, 168. Y levels are 12 and 12 + 88 = 100 |
| Fifteen 14 mm squares in three rows | Each edge is 7 from its center. Four pitches of 26.5 give the stated span of 106 |

A gives the upper-left square center directly from the left and top edges, (36.5, 112 − 31.5). B gives it from the upper-left hole, (12 + 24.5, 12 + 88 − 19.5). Both yield (36.5, 80.5).

The two 25.5 drops give Y 55 and 29.5. The 7.5 dimension runs rightward from the last top center to the last middle center. Equal X pitches make that offset common to the entire middle row. Top and bottom share X 36.5, 63, 89.5, 116, 142.5. The middle row uses X 44, 70.5, 97, 123.5, 150. Its centerline is 1 mm below the side recess centers.

These constraints fix every nominal edge under the stated drawing conventions. They do not specify manufacturing tolerances, material or thickness. The tests submit 74 lines, six arcs and eight circles, compare the complete primitive multiset with the private DXF after construction and check terminal reward.

## Grader scope

Use `development.Environment` for development scoring. Frozen runners retain their original scorer and historical results. The 46 original synthetic cases run against both strict scorers. The additional cases exercise positive separation, combined drill errors, inclusive diagonal tolerance, contour traversal and arc continuity. Adjacent split arcs are permitted. A chord interrupting an arc creates two runs. A contour that retraces more than twice the linear tolerance along the reference fails even if it stays in the distance band.

The scorer inherits 0.0002 mm curve flattening and eight-place endpoint rounding. It uses 256 buffer segments per quadrant with a circumscribed join correction (under 0.0000005 mm at the maximum configured tolerance). Vertex distance and center checks retain 1e-9 mm slack. Projected traversal is approximate near closely spaced edges. Contacts involving flattened arcs below the sampling resolution and arbitrary malformed third-party DXFs remain limitations. The regression suite measures known synthetic cases, not general verifier error rates.
