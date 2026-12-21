# Switch panel development audit

This pair stays in development. Reproduce with `.venv/Scripts/python -m pytest -q test_grade.py test_development.py test_plate_pair.py`. Use `.venv/Scripts/python plate_pair.py --dest tasks/review_copy` with a fresh destination to inspect the sheets. Each public directory contains only drawing.png.

## Reading the two public PNGs

I read the visible dimensions and extension lines at 3300 × 2550 without measuring pixels. This is a manual transcription by the implementer, not a blind second-reader study. The tests pin both PNG hashes. The reconstruction uses the transcription for each hash and takes no dimensions from PDF text, generator constants, manifests or reference entities. A changed raster needs another visual review.

For nominal XY reconstruction, use the lower-left envelope as (0, 0), with X right and Y up. The PNG specifies millimetres. The task supplies the absolute coordinate convention. Assume the horizontal and vertical alignments shown, square sides parallel to the outline and tangent corner rounds. No assumption of overall symmetry is needed.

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

## Five asymmetric pairs

Run `.venv/Scripts/python panels.py` once from the repository root to generate tasks/panels_marked. Use --dest with a fresh directory for another copy. Each part has one private reference and two public PNGs in separate task folders. A uses the left and top envelope. B uses the top-left mounting hole center. Both dimensions locate the first square center of the top row. Subsequent shifts are relative to the previous row's first center.

Run `.venv/Scripts/python test_panels.py` to verify the existing default files or `.venv/Scripts/python -m pytest -q test_panels.py` to regenerate and check all ten in temporary storage. The checks use manual readings pinned to PNG hashes, independently solved outline vertices and arcs, and public rectangle, line, arc and circle actions. The private reference is used for scoring and exact entity comparison. This is an implementer review with a separate construction, not a blinded study or an OCR test.

| Part | Squares | Holes | Primitive matches per sheet | Operations including submit | Minimum gap between contours (mm) |
|---|---:|---:|---:|---:|---:|
| Spindle guard | 21 | 7 | 111 | 49 | 8.077 |
| Pendant fascia | 19 | 9 | 106 | 50 | 3.000 |
| Cable saddle | 23 | 6 | 119 | 51 | 2.750 |
| Dual conduit guard | 22 | 7 | 119 | 54 | 4.000 |
| Harness yoke | 26 | 8 | 137 | 60 | 3.000 |

All ten saved constructions earned 1.0 in two batches. Gap measurements use flattened contours. Geometry and hashes have been reviewed during development. Treat each pair as one geometry in any later analysis. No model performance or manufacturing suitability is established.


### Revised markings

The 4680 × 2880 public sheets add radial leaders, direct corner dimensions, recess axes and matching S labels on row extension lines and schedules. Positive shifts run right and negative shifts left from the preceding row's first center. Omitted grid positions are spelled out. The column chain moves to the populated row at missing sites. Crossing extension lines break at dimension arrows.

I read each revised PNG, solved the outlines clockwise and used public polylines for the squares in a separate offline check. The retained regression uses rectangles. All ten scored 1.0 and matched the original and revised geometric primitives exactly. The earlier tasks/panels files stay separate. DXF class declarations changed order on regeneration, so the byte hashes differ. The offline script also compares with the earlier geometry when present. The original dimension chains remain, but no live test measured the effect on model difficulty.
