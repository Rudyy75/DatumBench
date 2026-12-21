# Run a CAD episode

Use the Python interpreter from the [root setup](../README.md#replay-both-runs). Generate the five pairs once from the repository root. The generator refuses to overwrite an existing directory.

```powershell
.venv/Scripts/python datumbench/panels.py --dest tasks/panels
```

The following example replays the first recorded trajectory one reply at a time. Run it from the repository root. To evaluate a policy, replace the recorded action with its response to the observation.

```python
import json
from pathlib import Path
import sys

sys.path.insert(0, "datumbench")
from development import Environment

env = Environment()
try:
    observation, metadata = env.reset(Path("tasks/panels/fork/hole"))
    for line in Path("results/actions/01.jsonl").read_text().splitlines():
        action = json.loads(line)
        observation, reward, done, truncated, info = env.step(action)
        if done or truncated:
            print(reward, info.get("defects", []))
            break
finally:
    env.close()
```

Expected reward is zero. The part has 21 square cutouts displaced 2 mm to the left. Compare [the overlay](../results/figures/01.png) with the [three action batches](../results/actions/01.jsonl).

## What the agent sees

Pass the observation to the agent. Keep the environment object, reference, metadata and final diagnostics on the evaluator side. The example runs trusted actions in one process. Run an untrusted agent separately and keep the repository out of its workspace because it contains the solutions.

On reset, the observation includes the drawing PNG, instructions and action limits. Each step returns the results of the requested operations and the remaining turn count. For example, `{"action":"circle","center":[12,138],"radius":3}` draws a hole. Use `list` to find its ID, `move` to adjust it and `render` to see the document.

Send one action or up to 32 at once. A failed action costs one operation and leaves earlier edits intact. An empty batch costs one operation. An oversized batch consumes its length up to the remaining budget without applying any edits.

Only `submit` triggers grading. If the agent runs out of turns or operations first, the episode ends with zero reward, even if it used `save`. Copy any DXF you want to keep before resetting or closing the environment.

## Register another part

Use a dimensioned main view and one planar DXF in millimetres with closed contours and disjoint openings. The reference origin is normalized to the lower-left envelope. Submission coordinates stay absolute.

```powershell
.venv/Scripts/python datumbench/prepare.py --drawing drawing.pdf --reference part.dxf --dest tasks/example
```

Review `tasks/example/public/drawing.png` against the part before evaluation. Pass `Path("tasks/example")` to reset. Manifests contain local paths, so regenerate after moving the source files. The [panel tests](../tests/test_panels.py) demonstrate reconstruction using public operations.

## Offline replay

[Public replay](../datumbench/replay.py) regenerates the reviewed tasks in temporary storage. It checks file hashes, submitted geometry and deterministic scores. A mismatch stops replay. Pass `--results results/helium` to replay the Helium High run, and add `--figures` to rebuild figures (including `results/figures/models.png`). Use the pinned Windows environment for exact PDF and PNG checks. Local fonts and rendering libraries can affect output.

## Optional live Helium evaluation

[run_helium.py](../datumbench/run_helium.py) requires the exact `agy` 1.6.1 binary hashed in the [protocol](../datumbench/protocol-controlled-v1.json) on `PATH`. Generate the runner's task directory once if absent, then verify it offline.

```powershell
.venv/Scripts/python datumbench/panels.py --dest tasks/controlled_v1
.venv/Scripts/python datumbench/run_helium.py
```

With an authenticated account and access to `gemini-helium-high`, the following command starts one live session and consumes quota.

```powershell
.venv/Scripts/python datumbench/run_helium.py --live 1
```

The runner refuses to overwrite an existing slot. Once all ten slots have completed, use `.venv/Scripts/python datumbench/run_helium.py --report` to audit and summarize the local records.

## Private Hydrogen audit

This audit requires the original workstation's private records and matching `agy` binary on `PATH`. Start in the repository root. This command makes no provider request.

```powershell
Push-Location datumbench
try {
    ../.venv/Scripts/python -c "import controlled as c; from pathlib import Path; c.TASKS=Path('../tasks/controlled_v1'); c.ROOT=Path('../runs/controlled_v1_retry3_retry5'); c.check_freeze(); print(c.paired_results([c.audit(i) for i in range(1,11)]))"
} finally {
    Pop-Location
}
```

The original trial 3 quota timeout remains in the original series. The trial 5 ACP timeout remains in the first continuation. The frozen runner's default report targets the original series and cannot summarize these retries. Never merge the raw directories or publish provider requests, session identifiers, quota records or machine paths.
