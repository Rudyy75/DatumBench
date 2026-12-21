# DatumBench

Independent replication inspired by [TechDraw AI](https://techdrawai.com/blog/connect-gemini-4-argon-to-autocad). Three Hydrogen High submissions completed under the [frozen ACP protocol](protocol-acp-v2.json). All three replayed successfully.

## Did the square placement failure recur?

Yes, in trial 2. The top row was 3.25 mm low and the bottom row was 2.25 mm low. Vertical pitch was 18 mm instead of 19 mm. This matches the vertical error TechDraw AI reported in two of three Hydrogen attempts. Our second trial also placed the left column 1 mm too far left, giving 20 mm horizontal pitch. The model reported aligning that column to the middle mounting holes. The observed offsets alone cannot establish why it chose the vertical positions.

| Trial | Correct square centers | Track A | Strict reward | Maximum square center error (mm) | Turns | CAD operations | Renders | Reported tokens | Seconds |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4/4 | Fail | 0 | 0 | 3 | 38 | 1 | 118,613 | 136.4 |
| 2 | 0/4 | Fail | 0 | 3.400 | 5 | 72 | 2 | 362,634 | 273.8 |
| 3 | 4/4 | Pass | 0 | 0 | 5 | 66 | 2 | 247,907 | 185.3 |

All three matched the 70 × 49 mm envelope, origin, millimetre units, six holes and four 14 mm square sizes. All missed the recess, outer corner radii and rounded opening. These are underdimensioned on the sheet. The strict results alone cannot isolate a reasoning failure. There were no malformed replies, rejected operations or infrastructure exclusions in these three trials. The earlier MCP incident is separate.

Track A passed 1/3 (33%, Wilson 95% interval 6–79%). Strict passed 0/3 (0%, 0–56%). Direct square placement was correct in 2/3 (67%, 21–94%). Track A counted trial 1's rounded opening as a fifth square candidate because its bounds were 14 × 14 mm. The frozen score stands. The separate placement diagnostic identifies axis-aligned square contours by their actual shape, then matches the four centers one-to-one by minimum total distance without shifting the submission. Across twelve squares, mean center error was 0.947 mm. This is a small pilot on one drawing with different inference settings from the publication.

With the retained local trial directories, run `.venv/Scripts/python compare_pilot.py` to audit all three sessions, print the measurements and regenerate the overlay at `runs/hydrogen-acp-v2/comparison.png`. A useful held-out follow-up would vary the dimension datum while holding a fully dimensioned part fixed.

## Reproduction on Windows

Use Python 3.14.7 with uv. From [Fluxpad](https://github.com/sssata/fluxpad/tree/8b2e752136033a81b9da01566e2e36ccafb966d6/CAD), place DWG Export/302_PLATE.PDF and EE Export/302_PLATE.DXF in assets/fluxpad. Tests verify both hashes.

    uv venv --python 3.14
    uv pip install -r requirements.txt
    .venv/Scripts/python -m pytest -q
    .venv/Scripts/python prepare.py --drawing assets/fluxpad/302_PLATE.PDF --reference assets/fluxpad/302_PLATE.DXF --dest tasks/fluxpad_plate

Choose a fresh destination each time. Only drawing.png may enter an isolated model workspace. Page 1 at 300 dpi gives 3300 x 2550 RGB, SHA-256 37363d3184a0d96f0af24746c83317fd5359b0321da49c328a511d246ed9ae49. The private preview adds (45, 24.5) mm to reference geometry only. Approximate contours are for inspection.

**Replication only.** Main view matches the preview but leaves the recess, radii and rounded opening underdimensioned. The title block says inches despite the millimetre DXF. Report those ambiguities separately from both scores. Keep assets local pending review of the proprietary notice alongside Fluxpad's GPLv3 LICENSE.md and PyMuPDF AGPL/commercial terms.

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

## Original Hydrogen High pilot (MCP, closed)

The first three-attempt protocol was frozen in runs/hydrogen-pilot/freeze.json. The launcher uses one fresh agy process, profile and conversation per attempt. Native MCP calls preserve CAD state inside that conversation. No conversation resume or automatic retry is attempted. Model response steps and CAD batches are counted separately. Step usage is summed and checked against final provider totals. The runner enforces a 360-second response deadline, 30-minute episode limit and 60 responses. The two-million-token check applies when usage arrives and cannot cap in-flight generation.

The CLI runs in an empty directory with the terminal sandbox requested. File, URL and command permissions are denied and a hook restricts calls to datum/drawing and datum/cad. The staged server receives only the public task, raster and runtime code. The evaluator scores privately after the process exits. The CLI runs as the host user. This does not establish OS containment of the entire process. Runtime hook failures can fail open.

Trial 1 used gemini-4-hydrogen-high via agy 1.6.1. The agent called drawing once and reported that it could not inspect the offloaded image. No CAD calls or DXF followed. Both tracks are ungraded. The earlier small synthetic images also produced offload messages, so the exact cause is unresolved. The CLI reported 23,111 tokens. Weekly and five-hour balances changed from 75.139% to 75.016% and 91.576% to 91.082% respectively. Trials 2 and 3 were withheld.

These commands check the retained local evidence and the direct image message format. The second command sends only an ACP initialize request to the local CLI. No images are sent to a model.

    .venv/Scripts/python audit_pilot.py runs/hydrogen-pilot/1
    .venv/Scripts/python acp_probe.py runs/hydrogen-pilot/1/backend/drawing.png

## Full-resolution synthetic ACP smoke test

One separately approved agy 1.6.1 session used gemini-4-hydrogen-low with direct PNG blocks. The model correctly identified a 3300 × 2550 synthetic input (purple circle, 294358) and a 2400 × 1500 CAD render with a new visual challenge (black circle, blue marker, 214243). The harness drew the marker and code on the feedback PNG only. The saved millimetre DXF contains one circle. No agent tool calls were recorded and the temporary working directory remained empty. The application restricted tool access and requested terminal sandboxing. The host process still ran under the user's account.

Recheck the recorded session locally without contacting a model.

    .venv/Scripts/python acp_smoke.py --audit runs/acp-smoke-e2a178e25879

This validates synthetic image transport only. It does not establish the provider's internal image resolution, technical drawing legibility or Hydrogen High performance.

## Revised replication (ACP v2)

The freeze covers three independent, sequential Hydrogen High trials. The original MCP incident stays separate. No pilot results will be pooled across protocols. The original sheet is retained for replication only. Report Track A and Track B independently, and discuss the ambiguous dimensions separately. Inspect trial 1 before continuing. Infrastructure errors stop collection without replacement.

Recreate the frozen task once if tasks/fluxpad_offline is absent, then verify the freeze offline. This requires the matching agy executable on PATH for hashing but does not launch it.

    .venv/Scripts/python prepare.py --drawing assets/fluxpad/302_PLATE.PDF --reference assets/fluxpad/302_PLATE.DXF --dest tasks/fluxpad_offline
    .venv/Scripts/python acp_pilot.py
    .venv/Scripts/python -m pytest -q

The adapter uses one new isolated profile and ACP session per trial. It attaches the public drawing and requested renders as inline PNGs and accepts JSON actions. File, terminal, URL and MCP permissions are denied. The CAD environment, reference and both graders remain in the evaluator process. The terminal sandbox and application controls do not establish OS isolation for the entire CLI. Model and effort are verified from session configuration. Usage totals sum one provider usage record per prompt, including the provider's reported totalTokens without adding cached or thinking counters again.

The live launcher requires separate approval and an explicit trial number. It never advances to another trial automatically. Evidence goes under runs/hydrogen-acp-v2. Once a trial exists, `acp_pilot.py --audit 1` checks its hashes, raw messages, attachments, actions, usage and independent CAD replay offline. Protocol drift, previous incomplete trials and session reuse block further collection. File hashes detect changes but are not signatures.
## Controlled datum study v1

The [study plan](EXPERIMENT.md) compares two dimension references on five reviewed parts. [The review](walkthrough.md) covers the cleanup and remaining limits. The [controlled freeze](protocol-controlled-v1.json) stands separately from the three Fluxpad trials. Keep both files unchanged. This set has been reviewed in development. Treat it as five pairs.

For a fresh checkout with the pinned Windows environment and the matching agy executable on PATH, generate the inputs once if tasks/controlled_v1 is absent. The generator refuses to overwrite a destination. These commands do not start agy.

    .venv/Scripts/python panels.py --dest tasks/controlled_v1
    .venv/Scripts/python controlled.py
    .venv/Scripts/python -m pytest -q

On the prepared workstation skip generation. The default command verifies the freeze and prints the run order. The test suite uses temporary folders and scripted ACP streams. The controlled checks include all ten reviewed drawings, exact CAD reconstruction, signed paired differences, a shifted square, truncation, unavailable image, session reuse, changed evidence and quota failures. In-memory usage values exercise accounting only.

Collection requires explicit approval. The controlled runner accepts one numbered slot with the live flag. Never use that flag for a readiness check. Inspect the first session before proceeding. An interruption or exclusion leaves its directory in runs/controlled_v1 and blocks later slots. Preserve the directory and investigate. There are no retries or automatic replacements.

After collection, audit any completed slot by number. The report requires all ten slots and replays each one. Both commands work offline. Keep all run evidence private. It contains provider messages, session IDs, local paths and quota records.

    .venv/Scripts/python controlled.py --audit 1
    .venv/Scripts/python controlled.py --report

Use session_seconds for elapsed session costs. The broader seconds field includes setup and verification. Reported totals include provider accounting as returned. The after-prompt token limit cannot stop in-flight generation. Positive account balance is required at launch and does not guarantee capacity for a whole attempt.
