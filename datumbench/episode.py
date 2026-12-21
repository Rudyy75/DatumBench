"""Offline scripted episodes. No provider or network access."""
from datetime import datetime, timezone
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from time import monotonic

import ezdxf

from environment import Environment, describe
from grade import published_plate
from prepare import digest

COUNTERS = ("input_tokens", "output_tokens", "thinking_tokens", "cache_read_tokens", "total_tokens")


def write(path, value):
    with path.open("x", encoding="utf8") as out:
        json.dump(value, out, allow_nan=False, sort_keys=True)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def check_response(response, model, conversation, previous):
    if not response:
        return "missing_response"
    if not isinstance(response, dict):
        return "malformed_response"
    if response.get("error"):
        error = response["error"]
        if error in ("quota_exhausted", "authentication_failure", "tool_error", "cli_crash", "timeout"):
            return error
        return "transport_error"
    if response.get("model") != model:
        return "identity_mismatch"
    session = response.get("conversation_id")
    if not isinstance(session, str) or not session.strip() or (conversation and conversation != session):
        return "session_mismatch"
    usage = response.get("usage", {})
    if not isinstance(usage, dict) or any(type(usage.get(k)) is not int or usage[k] < 0 for k in COUNTERS):
        return "missing_usage"
    if any(usage[k] < previous[k] for k in COUNTERS):
        return "counter_reset"
    if usage["total_tokens"] > 2_000_000:
        return "token_limit"
    if "action" not in response:
        return "missing_action"


def record(task, run, agent, *, plate=False, seed=0, model="scripted", offline=True):
    """The agent receives only public observations and returns structured actions."""
    run.mkdir(parents=True, exist_ok=False)
    env = Environment()
    started = monotonic()
    result = dict(status="interrupted", reward=None)
    try:
        obs, _ = env.reset(task, seed)
        (run / "drawing.png").write_bytes(obs["drawing"])
        (run / "prompt.txt").write_text(obs["prompt"], encoding="utf8")
        write(run / "manifest.json", dict(task_sha256=digest(task / "task.json"), seed=seed,
              model=model, plate=plate, offline=offline,
              interface={k: v for k, v in obs.items() if k not in ("drawing", "prompt")}))
        session = None
        previous = dict.fromkeys(COUNTERS, 0)
        with (run / "events.jsonl").open("x", encoding="utf8") as log:
            def emit(**event):
                event["time"] = datetime.now(timezone.utc).isoformat()
                print(json.dumps(event, allow_nan=False), file=log, flush=True)

            for turn in range(1, env.turns+1):
                begin = monotonic()
                try:
                    response = agent(obs)
                except (TimeoutError, ConnectionError, OSError) as error:
                    result["status"] = "timeout" if isinstance(error, TimeoutError) else "transport_error"
                    emit(error=result["status"])
                    break
                elapsed = monotonic()-begin
                emit(turn=turn, seconds=elapsed, response=response)
                failure = check_response(response, model, session, previous)
                if elapsed > 360 or monotonic()-started > 1800:
                    failure = "timeout"
                if failure:
                    result["status"] = failure
                    break
                session = response["conversation_id"]
                usage = response["usage"]
                delta = {key: usage[key]-previous[key] for key in COUNTERS}
                previous = usage.copy()
                obs, reward, done, truncated, info = env.step(response["action"])
                outputs = []
                for i, item in enumerate(obs["results"]):
                    data = item.copy()
                    if "image" in data:
                        name = f"render-{turn}-{i}.png"
                        (run / name).write_bytes(data.pop("image"))
                        data["screenshot"] = name
                    outputs.append(data)
                emit(turn=turn, results=outputs, turns_remaining=env.turns, token_delta=delta)
                if done or truncated:
                    if done:
                        if plate:
                            info["comparison"] = published_plate(env.reference, env.path)
                        write(run / "score.json", info)
                    result.update(status="submitted" if done else "truncated", reward=reward,
                                  turns=turn, operations=env.public["operations"]-env.remaining, usage=usage)
                    break
    finally:
        try:
            if env.workspace and env.path.exists():
                copyfile(env.path, run / ("submission.dxf" if env.done else "unsubmitted.dxf"))
            result["elapsed_seconds"] = monotonic()-started
            result["hashes"] = {p.name: digest(p) for p in run.iterdir() if p.is_file()}
            write(run / "result.json", result)
        finally:
            try:
                env.close()
            except OSError as error:
                write(run / "cleanup.json", {"error": type(error).__name__})
    return result


def geometry(path):
    doc = ezdxf.readfile(path)
    return doc.units, [describe(i, e) for i, e in enumerate(doc.modelspace())]


def events(run):
    data = [json.loads(line) for line in (run / "events.jsonl").read_text(encoding="utf8").splitlines()]
    return [{k: v for k, v in e.items() if k not in ("time", "seconds")} for e in data]


def replay(task, run):
    """Rebuild in a separate workspace and compare all deterministic outputs."""
    if not (run / "result.json").exists():
        return dict(status="interrupted", reward=None)
    result = read(run / "result.json")
    for name, expected in result["hashes"].items():
        if (Path(name).name != name or (run / name).is_symlink()
                or not (run / name).is_file() or digest(run / name) != expected):
            raise ValueError(f"Changed artifact {name}")
    if result["status"] not in ("submitted", "truncated"):
        return dict(status=result["status"], reward=None)
    manifest = read(run / "manifest.json")
    if digest(task / "task.json") != manifest["task_sha256"]:
        raise ValueError("Task changed")
    original = events(run)
    responses = iter(e["response"] for e in original if "response" in e)
    with TemporaryDirectory() as folder:
        new = Path(folder) / "replay"
        rebuilt = record(task, new, lambda _: next(responses, None), plate=manifest["plate"],
                         seed=manifest["seed"], model=manifest["model"], offline=manifest["offline"])
        if events(new) != original:
            raise ValueError("Transition mismatch")
        for key in ("status", "reward", "turns", "operations", "usage"):
            if result[key] != rebuilt[key]:
                raise ValueError(f"Changed {key}")
        if result["hashes"].keys() != rebuilt["hashes"].keys():
            raise ValueError("Artifact set mismatch")
        for name in rebuilt["hashes"]:
            if name.endswith(".dxf"):
                if geometry(run / name) != geometry(new / name):
                    raise ValueError("Geometry mismatch")
            elif name != "events.jsonl" and result["hashes"][name] != rebuilt["hashes"][name]:
                raise ValueError(f"Replay mismatch {name}")
    return dict(status=result["status"], reward=result["reward"])


def privileged_episode(task, run, plate=False):
    from itertools import batched
    from policy import construction
    from prepare import load_task

    public, reference, _ = load_task(task)
    batches = batched(construction(reference), public["batch"])

    def constructor(_):
        return dict(model="privileged", conversation_id=run.name, usage=dict.fromkeys(COUNTERS, 0),
                    action=list(next(batches, ())))

    return record(task, run, constructor, plate=plate, model="privileged")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--construct", action="store_true", help="Record a new privileged construction")
    parser.add_argument("--plate", action="store_true", help="Include Fluxpad comparison when constructing")
    args = parser.parse_args()
    if args.construct:
        privileged_episode(args.task, args.run, args.plate)
    elif args.plate:
        parser.error("Replay uses the comparison setting in the manifest")
    print(replay(args.task, args.run))
