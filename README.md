# DatumBench

Can a model turn a dimensioned drawing into a part that fits? DatumBench is an RL environment for 2D CAD. The agent draws, inspects and edits a part. On submission, a geometry checker compares its DXF with a private reference and returns 1 or 0.

In one task, Gemini 4 Hydrogen High missed a 13 mm offset. **All 23 square openings ended up 13 mm too low.** The agent got every square size and every gap right.

[See the failed part](results/figures/07.png) · [Read the study](results/REPORT.md) · [Run an episode](docs/environment.md)

## The experiment

Each of five parts comes with two drawings. One locates the first square from the outside edges. The other measures from a mounting hole. Both describe exactly the same part.

Hydrogen High passed two of five drawings each way. The difference showed up in the placement of the squares. On average, 77.7% of their centers were within tolerance using edges, compared with 40.0% using holes. Invalid parts score zero on this measure.

![Passes and square centers within tolerance for each design](results/figures/pairs.png)

These are ten scored attempts, including two retries after infrastructure failures. The [report](results/REPORT.md) explains what the retries and small sample mean for interpretation.

## Replay the ten submissions

Run these commands from the repository root on Windows with uv. Replay runs locally without a model account.

```powershell
uv venv --python 3.14.7
uv pip install -r datumbench/requirements.txt
.venv/Scripts/python datumbench/replay.py
.venv/Scripts/python -m pytest -q
```

The replay regenerates each drawing and reference, checks their hashes, then runs the [recorded CAD actions](results/actions). It stops if the submitted geometry or scores differ. Add `--figures` to rebuild the plots.

The [Fluxpad pilot](docs/pilot.md) uses optional third-party files. Tests that need them skip when those files are absent.

## Build a task

The [environment guide](docs/environment.md) covers the Python interface and adding a drawing. The [grader](datumbench/development.py) checks absolute placement and geometry to 0.05 mm. Each episode allows 60 replies and 300 operations, with up to 32 operations per reply.
