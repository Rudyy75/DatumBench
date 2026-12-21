# Run a CAD episode

Use the Python interpreter from the [root setup](../README.md#replay-all-ten-submissions). Generate the five pairs once from the repository root. The generator refuses to overwrite an existing directory.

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

## Agent boundary

- Pass only the observation to the agent. Reset supplies PNG bytes under `drawing`, instructions, action parameters and limits. Later observations contain per-operation results and remaining turns. A render returns PNG bytes of the current document.
- Send one dictionary or a list of up to 32 dictionaries. For example, `{"action":"circle","center":[12,138],"radius":3}` adds a hole. Use `list` to review entities and `move` with an entity ID and delta to adjust a position.
- Invalid operations spend budget. Earlier edits persist. An empty batch costs one operation. An oversized batch is rejected and charged up to the remaining budget. A reset discards the document.
- `submit` terminates and grades the document. `save` alone earns nothing. Running out of turns or operations without submission truncates the episode with zero reward. Copy the artifact before reset or close if you need it.
- Keep the environment object, task directory, metadata, final diagnostics and reference files inside the evaluator. For untrusted policies, run the agent separately. This example runs trusted local actions in process. The repository contains solutions, so agents with repository access can read the answers.

## Register another part

Use a dimensioned main view and one planar DXF in millimetres with closed contours and disjoint openings. The reference origin is normalized to the lower-left envelope. Submission coordinates stay absolute.

```powershell
.venv/Scripts/python datumbench/prepare.py --drawing drawing.pdf --reference part.dxf --dest tasks/example
```

Review `tasks/example/public/drawing.png` against the part before evaluation. Pass `Path("tasks/example")` to reset. Manifests contain local paths, so regenerate after moving the source files. The [panel tests](../tests/test_panels.py) demonstrate reconstruction using public operations.

## Reproduction boundaries

[Public replay](../datumbench/replay.py) regenerates the reviewed tasks in temporary storage. It checks file hashes, submitted geometry and deterministic scores. A mismatch stops replay. Use the pinned Windows environment for exact PDF and PNG checks. Local fonts and rendering libraries can affect output.

The historical runners resolve files from the working directory. Keep the frozen modules, protocols and pins together. For a private audit of the retained continuation on the original workstation, start in the repository root and use the matching agy binary on PATH for hashing. This command makes no provider request.

```powershell
Push-Location datumbench
try {
    ../.venv/Scripts/python -c "import controlled as c; from pathlib import Path; c.TASKS=Path('../tasks/controlled_v1'); c.ROOT=Path('../runs/controlled_v1_retry3_retry5'); c.check_freeze(); print(c.paired_results([c.audit(i) for i in range(1,11)]))"
} finally {
    Pop-Location
}
```

The original trial 3 quota timeout remains in the original series. The trial 5 ACP timeout remains in the first continuation. The frozen runner's default report targets the original series and cannot summarize these retries. Never merge the raw directories or publish provider requests, session identifiers, quota records or machine paths.
