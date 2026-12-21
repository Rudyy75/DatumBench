# DatumBench

DatumBench is a 2D CAD environment for testing where multimodal agents lose precision. An agent reads a dimensioned drawing, builds a part through CAD actions, and submits a DXF. A geometry checker returns a binary reward. The action trace lets you locate the first misplaced feature and follow the error through later edits.

**One missed offset moved 23 openings.** On the Saddle drawing, Gemini 4 Hydrogen High placed the upper mounting holes at 141 mm. The drawing specified 141 mm *between rows*, with the lower row 13 mm above the base. Both attempts made that error. When the squares were located from an outside edge, all 23 centers were correct. When located from a mounting hole, all 23 shifted down 13 mm. Both parts failed.

[Compare the edge drawing](results/figures/02.png) · [Compare the hole drawing](results/figures/07.png) · [Read the study](results/REPORT.md)

## The task

Five parts, two drawings per part, one reference DXF per pair. Only the dimensions locating the first square change. This lets an evaluator test whether a model can transfer a measurement between reference points while holding the target geometry fixed.

| Agent interface | Contract |
|---|---|
| Observation | Drawing PNG, task instructions, remaining budget and action results |
| Actions | Draw, edit, inspect, render and submit a persistent CAD document |
| Reward | 1 for a valid submitted part within 0.05 mm, otherwise 0. Infrastructure failures are ungraded. |
| Budget | 60 replies, 300 attempted operations, up to 32 per batch |

**Hydrogen High passed 2/5 in each condition.** Mean square-center recall was 77.7% from edges and 40.0% from holes. Invalid parts receive zero recall, including both Saddle submissions. Two infrastructure exclusions led to authorized retries. These are descriptive results on five reviewed designs.

![Strict pass or fail and scored square centers for each pair](results/figures/pairs.png)

## Replay all ten submissions

Tested on Windows with CPython 3.14.7 and uv. Run from the repository root. No API key, model access or external drawing download is needed.

```powershell
uv venv --python 3.14.7
uv pip install -r datumbench/requirements.txt
.venv/Scripts/python datumbench/replay.py
.venv/Scripts/python -m pytest -q
```

Replay regenerates the inputs, checks their frozen hashes, applies the [recorded actions](results/actions), and verifies the submitted geometry and scores. Add `--figures` to rebuild the charts and overlays. Tests requiring the [optional Fluxpad pilot](docs/pilot.md) skip when its assets are absent.

## Use the environment

[Run an episode or register a drawing](docs/environment.md) · [Inspect the grader](datumbench/development.py) · [Read the frozen study plan](datumbench/EXPERIMENT.md) · [Download trial metrics](results/trials.csv)

Inspired by [TechDraw AI’s CAD reconstruction experiment](https://techdrawai.com/blog/connect-gemini-4-argon-to-autocad). The controlled drawings, environment and grader are independently implemented.
