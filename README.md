# DatumBench

Can a model turn a dimensioned drawing into a part that fits? DatumBench is a verifiable RL environment for 2D CAD. The agent draws, inspects and edits a DXF part across turns. On submission, a geometry checker compares it against a private reference and returns `1` or `0`.

Across five paired parts (ten drawings each), **Gemini 4 Hydrogen High passed 4/10** and **Gemini Helium High passed 9/10** under the same frozen protocol. Both models failed **Yoke / Hole** with the same **12 mm upper-hole datum offset** - Helium High even spent 580,176 tokens and three renders shifting the squares instead of fixing the wrong hole row.

![Hydrogen High vs Helium High pass rates and square centers within tolerance](results/figures/models.png)

[Read the study](results/REPORT.md) · [Hydrogen Saddle / Hole](results/figures/07.png) · [Helium Yoke / Hole](results/helium/figures/05.png) · [Run an episode](docs/environment.md)

## How an episode works

```mermaid
flowchart TD
    Part["One part design"] --> Drawings["Two drawings of the same part"]
    Part --> Ref["Private reference DXF"]
    Drawings -->|Edge or hole datum| Reset["reset() · Start with a blank DXF"]
    Reset -->|Drawing, rules and budgets| Agent["Model agent"]
    Agent -->|JSON action or batch| Env["step() · Draw, edit, inspect or submit"]
    Env -->|Results, errors, renders and remaining budget| Agent
    Env -->|Submitted DXF| Grade{"Valid geometry and match<br/>within 0.05 mm?"}
    Ref -.-> Grade
    Grade -->|Yes| Pass(["Reward 1"])
    Grade -->|No| Fail(["Reward 0"])
    Env -->|Budget exhausted before submission| Fail
```

The agent has 60 turns and 300 operations, with up to 32 operations per turn. It can request a render of its current drawing. The reference DXF stays hidden from the agent during evaluation.

## The experiment

Each of five parts comes with two drawings of the exact same DXF. One locates the first square from the outside edges (*edge*); the other measures from a mounting hole center (*hole*).

| Model | Strict passes | Edge | Hole | Mean scored square-center recall (edge / hole) | Tokens | Infra retries |
|---|---:|---:|---:|---:|---:|---:|
| Gemini 4 Hydrogen High | **4/10** | 2/5 | 2/5 | 77.7% / 40.0% | 1,174,633 | 2 |
| Gemini Helium High | **9/10** | 5/5 | 4/5 | 100.0% / 80.0% | 1,725,064 | 0 |

Invalid parts score zero on square-center recall. Both runs use a single attempt per drawing and withhold a calculator or Python tool; the [report](results/REPORT.md) documents those limits, retries, and exact error traces.

## Replay both runs

Run these commands from the repository root on Windows with `uv`. Replay runs locally without a model account.

```powershell
uv venv --python 3.14.7
uv pip install -r datumbench/requirements.txt
.venv/Scripts/python datumbench/replay.py
.venv/Scripts/python datumbench/replay.py --results results/helium
.venv/Scripts/python -m pytest -q
```

Replay regenerates each drawing and reference, checks their hashes, then runs the recorded actions ([Hydrogen](results/actions) · [Helium](results/helium/actions)). It stops if geometry or scores differ. Add `--figures` to rebuild plots (including `results/figures/models.png` when run on `results/helium`).

The [Fluxpad pilot](docs/pilot.md) uses optional third-party files; tests that need them skip when absent.

## Key files

- [environment.py](datumbench/environment.py) - deterministic `reset / step / render / close` CAD environment (R2013 mm, 60 replies, 300 ops, 32 ops/batch)
- [development.py](datumbench/development.py) & [grade.py](datumbench/grade.py) - strict geometry verifier (0.05 mm inclusive tolerance, units, origin, topology, arcs, bipartite matching)
- [prepare.py](datumbench/prepare.py) & [panels.py](datumbench/panels.py) - public/private task packaging and paired drawing generator
- [policy.py](datumbench/policy.py) - privileged reference policy proving every task reaches reward `1.0` via public operations
- [replay.py](datumbench/replay.py) - offline hash-checked replay for any results folder
- [run_helium.py](datumbench/run_helium.py) - standalone runner that ran `gemini-helium-high` against the frozen protocol without altering Hydrogen hashes

Other files in `datumbench/` are the frozen Hydrogen ACP harness (`controlled.py`, `acp_*.py`, `pilot.py`) kept untouched so `protocol-controlled-v1.json` hashes still verify. See [docs/environment.md](docs/environment.md) to add a drawing or run an episode.
