"""Replay the ten published action sequences locally. No provider or private logs."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from controlled import Environment, square_metrics
from episode import geometry, read
from panels import generate
from pilot import require
from prepare import digest

SOURCE = Path(__file__).resolve().parent
RESULTS = SOURCE.parent / "results"


def replay(folder, row, expected, figures=None, results=RESULTS):
    trial = row["trial"]
    actions = (results / "actions" / f"{int(trial):02}.jsonl").read_text().splitlines()
    require(len(actions) == int(row["turns"]), f"Trial {trial}: turn count changed")
    env = Environment()
    try:
        env.reset(folder)
        renders = rejected = 0
        for turn, line in enumerate(actions, 1):
            obs, reward, done, truncated, info = env.step(json.loads(line))
            require(not truncated and done == (turn == len(actions)), f"Trial {trial}: termination changed")
            renders += sum("image" in item for item in obs["results"])
            rejected += sum(not item["ok"] for item in obs["results"])
        squares = square_metrics(env.reference, env.path if "units" in info else None, env.tolerance)
        encoded = json.dumps(geometry(env.path), sort_keys=True).encode()
        actual = dict(strict=info, squares=squares, geometry_sha256=sha256(encoded).hexdigest())
        require(actual == expected, f"Trial {trial}: geometry or score changed")
        counts = dict(reward=reward, hits=squares["hits"], expected=squares["expected"],
                      operations=env.public["operations"] - env.remaining, renders=renders, rejected=rejected)
        for key, value in counts.items():
            require(int(row[key]) == value, f"Trial {trial}: {key} changed")
        if figures:
            figures.mkdir(parents=True, exist_ok=True)
            from figures import comparison
            comparison(figures, row, folder, env)
        print(f"{trial:>2}  {row['task']:<14} reward {reward:g}   centers {squares['hits']}/{squares['expected']}")
    finally:
        env.close()


def verify(tasks, figures=None, results=RESULTS):
    plan = read(SOURCE / "protocol-controlled-v1.json")
    for name, checksum in plan["sources"].items():
        source = (SOURCE / name).read_text(encoding="utf8")
        require(sha256(source.encode()).hexdigest() == checksum, f"Frozen source changed: {name}")
    with (results / "trials.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    scores = read(results / "scores.json")
    require([r["task"] for r in rows] == plan["order"], "Trial order changed")
    for index, row in enumerate(rows, 1):
        require(row["trial"] == str(index), "Trial number changed")
        folder = tasks / row["task"]
        entry = plan["tasks"][row["task"]]
        private = folder.parent / "private"
        for path, key in [(folder / "public/drawing.png", "png_sha256"),
                          (private / "reference.dxf", "reference_sha256"),
                          (private / (folder.name + ".pdf"), "drawing_sha256")]:
            require(digest(path) == entry[key], f"Frozen input changed: {path}")
        replay(folder, row, scores[str(index)], figures, results)
    if figures:
        figures.mkdir(parents=True, exist_ok=True)
        from figures import summary
        summary(figures, rows)
        if results != RESULTS and (RESULTS / "trials.csv").exists():
            from figures import compare_models
            with (RESULTS / "trials.csv").open(newline="") as stream:
                baseline = list(csv.DictReader(stream))
            compare_models(RESULTS / "figures/models.png", baseline, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figures", action="store_true", help="Rebuild figures under --results")
    parser.add_argument("--results", type=Path, default=RESULTS, help="Results directory to replay")
    args = parser.parse_args()
    results = args.results.resolve()
    with TemporaryDirectory() as tmp:
        tasks = Path(tmp) / "tasks"
        generate(tasks)
        verify(tasks, results / "figures" if args.figures else None, results)
