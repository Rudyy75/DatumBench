# DatumBench

Independent replication inspired by [TechDraw AI](https://techdrawai.com/blog/connect-gemini-4-argon-to-autocad). Synthetic transport verified. No model benchmark results.

## Reproduction on Windows

Use Python 3.14.7 with uv. From [Fluxpad](https://github.com/sssata/fluxpad/tree/8b2e752136033a81b9da01566e2e36ccafb966d6/CAD), place DWG Export/302_PLATE.PDF and EE Export/302_PLATE.DXF in assets/fluxpad. Tests verify both hashes.

    uv venv --python 3.14
    uv pip install -r requirements.txt
    .venv/Scripts/python -m pytest -q
    .venv/Scripts/python prepare.py --drawing assets/fluxpad/302_PLATE.PDF --reference assets/fluxpad/302_PLATE.DXF --dest tasks/fluxpad_plate

Choose a fresh destination each time. Only drawing.png may enter an isolated model workspace. Page 1 at 300 dpi gives 3300 x 2550 RGB, SHA-256 37363d3184a0d96f0af24746c83317fd5359b0321da49c328a511d246ed9ae49. The private preview adds (45, 24.5) mm to reference geometry only. Approximate contours are for inspection.

**Admission pending.** Main view matches the preview but leaves the recess, radii and rounded opening underdimensioned. The title block says inches despite the millimetre DXF. Keep assets local pending review of the proprietary notice alongside Fluxpad's GPLv3 LICENSE.md and PyMuPDF AGPL/commercial terms.

## Synthetic transport

agy 1.6.1, gemini-4-hydrogen-low, two separate synthetic conversations. No benchmark. The first request failed when PreToolUse rejected the generic call_mcp_tool wrapper. agy still returned SUCCESS. The corrected gate checks both ServerName and ToolName. The second session returned red and green, matching both independently randomized PNG fills, and saved a single R2013 circle. The evaluator checks CLI events, MCP transcript, session IDs, pixels and DXF. It does not contact agy during verification.

    .venv/Scripts/python verify_smoke.py runs/datum-88olffwf

Local runs are ignored. The two attempts reported 30,785 and 22,567 total tokens. Five-hour and weekly balances displayed 92% and 75% before and after. Rounded balances do not establish zero cost. Cached and thinking counters are reported separately and are not added to totals.

An empty temporary working directory and fresh profile separated the session from the project. The local permission report denied file reads and writes, commands and URL access. Only the smoke MCP server was registered. The hook recorded exactly three calls in the successful run. This is application-level isolation. Built-in tools were still advertised, hooks can fail open on runtime errors, and the process ran with the user's OS permissions. Do not use this launcher for benchmark collection. Harden containment and validate the benchmark adapter, identity, session resume and quota handling before collecting data. Hydrogen High requires separate approval.

## Offline pilot

Use a fresh destination if an earlier task.json lacks the public section. Registration accepts a one-based page and optional crop in page points. The evaluator keeps the original paths and hashes. Review the drawing manually before admission. The example defaults to 60 turns, 300 attempted operations, 32 per batch, 0.05 mm tolerance and R2013 millimetres. The task version and SHA-256 hashes identify the inputs. Use Environment.reset(task_folder), step(action_or_list), render() and close(). The second reset return value and final step info are private.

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

## Offline construction and replay

After preparing a new task, run these commands from the repository root. Use a fresh run name on each construction. Omit --plate for other parts.

    .venv/Scripts/python policy.py tasks/fluxpad_plate
    .venv/Scripts/python episode.py tasks/fluxpad_plate runs/privileged-01 --construct --plate
    .venv/Scripts/python episode.py tasks/fluxpad_plate runs/privileged-01

The constructor has reference access and records zero provider tokens. The final command rebuilds in a temporary directory and checks the task hash, event sequence, stored images, DXF geometry, rewards and both scores. Retain the original task folder and source reference. Hashes detect local changes but do not authenticate the author. Truncations score zero. Infrastructure failures and interruptions stay ungraded. A cleanup error is recorded separately after persistence.

The offline callback receives public observations and returns a structured action or batch with model, conversation_id and cumulative usage. Tests simulate failures without invoking agy. Time limits are checked after callback return.

The local MCP subset in cad_stdio.py accepts a task directory and a new run path. The drawing tool returns the public interface and PNG once. The cad tool takes an actions array. Each call counts as one scripted turn. A separate process test exercises invalid requests, rendering, submission and replay with zero provider tokens.

    .venv/Scripts/python -m pytest -q test_episode.py -k mcp

This scripted bridge does not verify an agy session or enforce OS isolation. Live quota checks, cross-run session isolation, enforced timeouts, provider integration and experiment freeze remain pending. The pilot drawing still requires review. Procedural expansion and benchmark collection remain on hold.
