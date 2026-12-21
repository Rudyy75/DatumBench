"""Controlled datum study. Default and audit paths never start agy."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import os
import json
from math import dist
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from uuid import UUID

from shapely import Polygon

from acp_pilot import VERSION, advance, blocks, hashes, response
from acp_smoke import Client, DENY, isolate
from development import Environment
from episode import COUNTERS, check_response, geometry, read, write
from grade import center, features, match, size
from pilot import LIMITS, MODEL, local, require
from prepare import digest, load_task

ROOT = Path("runs/controlled_v1")
TASKS = Path("tasks/controlled_v1")
FREEZE = Path("protocol-controlled-v1.json")
SEED = 20261220
DESIGNS = ("comb", "fork", "pendant", "saddle", "yoke")


def schedule():
    rng = random.Random(SEED)
    designs = list(DESIGNS)
    rng.shuffle(designs)
    start = rng.randrange(2)
    return [key + "/" + ("edge", "hole")[(i+start) % 2]
            for i, key in enumerate(designs*2)]


def settings():
    agy = shutil.which("agy")
    require(agy, "missing agy executable")
    pins = Path("requirements.txt").read_text().splitlines()
    for pin in pins:
        name, expected = pin.split("==")
        require(version(name) == expected, "dependency changed: "+name)
    files = ("controlled.py development.py grade.py panels.py acp_pilot.py acp_smoke.py "
             "acp_probe.py cad_stdio.py pilot.py policy.py episode.py environment.py prepare.py "
             "requirements.txt EXPERIMENT.md").split()
    sources = {f: sha256(Path(f).read_text(encoding="utf8").encode()).hexdigest() for f in files}
    tasks, references, prompts = {}, {}, set()
    for name in schedule():
        folder = TASKS / name
        public, ref, tol = load_task(folder)
        key, variant = name.split("/")
        data = read(folder / "task.json")
        pdf = folder.parent / "private" / (variant+".pdf")
        drawing = Path(data.pop("drawing"))
        require(ref == (folder.parent / "private/reference.dxf").resolve()
                and drawing.resolve() == pdf.resolve()
                and digest(pdf) == data["drawing_sha256"], "task path or PDF changed")
        data.pop("reference")
        require(tol == .05 and (public["turns"], public["operations"], public["batch"]) == (60, 300, 32),
                "unexpected task limits")
        require(references.setdefault(key, data["reference_sha256"]) == data["reference_sha256"],
                "mismatched pair")
        env = Environment()
        try:
            prompts.add(blocks(env.start(public))[0]["text"])
        finally:
            env.close()
        tasks[name] = data
    require(len(prompts) == 1 and len(set(references.values())) == 5
            and len({t["png_sha256"] for t in tasks.values()}) == 10, "invalid design set")
    return dict(study="controlled_v1", seed=SEED, order=schedule(), tasks=tasks, prompt=prompts.pop(),
                model=MODEL, cli_version=VERSION, agy_sha256=digest(Path(agy)), python=sys.version,
                packages=pins, sources=sources, deny=DENY, tools=[], concurrency=1, limits=LIMITS,
                scoring="development.grade, explicit submit, inclusive 0.05 mm, truncation zero",
                analysis="EXPERIMENT.md", transport="ACP stdio, inline PNG, one fresh session per slot")


def check_freeze():
    require(read(FREEZE) == settings(), "controlled protocol drift")


def square_metrics(reference, submission, tolerance):
    def squares(path, relative):
        cuts = features(path, relative)[2]
        return [center(r) for r in cuts if Polygon(r).equals(r.envelope)
                and abs(size(r)[0]-size(r)[1]) <= 1e-7]

    target = squares(reference, True)
    actual = squares(submission, False) if submission else []
    hits = match(target, actual, lambda a, b: dist(a, b) <= tolerance+1e-9)
    return dict(expected=len(target), found=len(actual), hits=hits, recall=hits/len(target))


def session(task, run, client, work, *, replay=False):
    state = client.open(work)
    cid = client.session
    require(client.version == VERSION and str(UUID(cid)) == cid, "version or session mismatch")
    if not replay:
        write(run.parent / (cid+".session"), run.name)
    client.select(state)
    total = dict.fromkeys(COUNTERS, 0)
    malformed = False
    renders = invalid = errors = 0
    env = Environment()
    try:
        obs, _ = env.reset(task)
        prompt = blocks(obs)
        plan = read(FREEZE)
        entry = plan["tasks"][task.relative_to(TASKS).as_posix()]
        require(prompt[0]["text"] == plan["prompt"]
                and sha256(obs["drawing"]).hexdigest() == entry["png_sha256"]
                and env.tolerance == entry["tolerance_mm"]
                and digest(env.reference) == entry["reference_sha256"], "wrong input")
        with (run / "turns.jsonl").open("x", encoding="utf8") as log:
            for turn in range(1, env.turns+1):
                require(client.selected and client.model == MODEL and not list(work.iterdir()), "unsafe session")
                begin = time.monotonic()
                text = client.call("session/prompt", dict(sessionId=cid, prompt=prompt))
                require(time.monotonic()-begin <= LIMITS["response_seconds"], "response timeout")
                require(not list(work.iterdir()), "workspace changed")
                reply = response(text, cid, advance(total, client.usage))
                failure = check_response(reply, MODEL, cid, total)
                require(not failure, failure)
                total = reply["usage"]
                malformed = reply["format_error"]
                errors += malformed
                obs, reward, done, truncated, info = env.step(reply["action"])
                renders += sum("image" in item for item in obs["results"])
                invalid += sum(not item["ok"] for item in obs["results"])
                prompt = blocks(obs, malformed)
                print(json.dumps(dict(turn=turn, reply=reply, feedback=prompt),
                                 allow_nan=False), file=log, flush=True)
                if done or truncated:
                    valid = done and "units" in info
                    squares = square_metrics(env.reference, env.path if valid else None, env.tolerance)
                    write(run / "score.json", dict(strict=info, squares=squares))
                    return dict(status="submitted" if done else "truncated", session=cid, reward=reward,
                                turns=turn, operations=env.public["operations"]-env.remaining, usage=total,
                                renders=renders, rejected=invalid, malformed=errors, squares=squares)
    finally:
        try:
            if env.workspace and env.path.exists():
                shutil.copyfile(env.path, run / ("submission.dxf" if env.done else "unsubmitted.dxf"))
        finally:
            env.close()


def replay(task, run):
    # Feed recorded ACP replies through the same parser, configuration checks and CAD transitions.
    wire = run / "wire"
    with tempfile.TemporaryDirectory() as tmp, (wire / "events.jsonl").open(encoding="utf8") as stream:
        dest = Path(tmp)
        work = dest / "empty"
        work.mkdir()
        (dest / "wire").mkdir()
        with open(os.devnull, "w", encoding="utf8") as sink, redirect_stdout(sink):
            client = Client(SimpleNamespace(stdin=sink, stdout=stream), dest / "wire", MODEL)
            result = session(task, dest, client, work, replay=True)
        original = read(wire / "request-2.json")
        require(original["params"]["cwd"] == read(run / "isolation.json")["cwd"], "wrong workspace")
        original["params"]["cwd"] = str(work)
        require(original == read(dest / "wire/request-2.json"), "session request mismatch")
        for file in [*wire.iterdir(), run / "score.json", run / "turns.jsonl"]:
            if file.name != "request-2.json":
                require(digest(file) == digest(dest / file.relative_to(run)), "replay mismatch: "+file.name)
        require(set(f.name for f in wire.iterdir()) == set(f.name for f in (dest/"wire").iterdir()),
                "request set mismatch")
        for name in ("submission.dxf", "unsubmitted.dxf"):
            a, b = run / name, dest / name
            require(a.exists() == b.exists() and (not a.exists() or geometry(a) == geometry(b)), "DXF changed")
        return result


def balances(data):
    require(data.get("status") == "SUCCESS", "quota unavailable")
    buckets = {}
    for group in data["command"]["data"]["groups"]:
        if group["name"] == "Gemini Models":
            for bucket in group["buckets"]:
                window = bucket["window"]
                require(window not in buckets, "duplicate quota window")
                buckets[window] = bucket["remaining_fraction"]
    require({"5h", "weekly"} <= buckets.keys(), "missing quota window")
    require(all(type(v) in (int, float) and 0 <= v <= 1 for v in buckets.values()), "invalid quota")
    return buckets


def collect(task, run):
    with tempfile.TemporaryDirectory(prefix="datum-") as tmp:
        work, env, cmd = isolate(Path(tmp), run / "isolation.json")

        def snapshot(name):
            data = json.loads(local([cmd[0], "usage", "--json"], work, env))
            write(run / name, data)
            return balances(data)

        require(min(snapshot("before.json").values()) > 0, "quota exhausted")
        check_freeze()
        require(digest(Path(cmd[0])) == read(FREEZE)["agy_sha256"], "CLI changed")
        proc = subprocess.Popen(cmd, env=env, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, encoding="utf8")
        started = time.monotonic()
        timer = threading.Timer(LIMITS["seconds"], proc.kill)
        timer.start()
        try:
            result = session(task, run, Client(proc, run / "wire", MODEL), work)
            elapsed = time.monotonic()-started
            require(elapsed <= LIMITS["seconds"] and not timer.finished.is_set(), "episode timeout")
            write(run / "timing.json", dict(session_seconds=elapsed))
        finally:
            timer.cancel()
            try:
                proc.stdin.close()
                proc.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()
            finally:
                snapshot("after.json")
        require(proc.returncode == 0 and not list(work.iterdir()), "CLI exit or workspace failure")
        return result


def audit(index):
    run = ROOT / str(index)
    name = schedule()[index-1]
    result = read(run / "result.json")
    require(result["status"] in ("submitted", "truncated"), "incomplete or excluded attempt")
    require(result["task"] == name and result["hashes"] == hashes(run), "changed artifacts")
    require(read(run / "protocol.json") == read(FREEZE), "changed protocol")
    cid = result["session"]
    require(str(UUID(cid)) == cid and read(ROOT / (cid+".session")) == run.name, "session mismatch")
    require(read(run / "timing.json")["session_seconds"] == result["session_seconds"], "timing mismatch")
    require(min(balances(read(run / "before.json")).values()) > 0, "invalid initial balance")
    balances(read(run / "after.json"))
    verified = replay(TASKS / name, run)
    require(all(result[k] == v for k,v in verified.items()), "result mismatch")
    return result


def attempt(index):
    require(1 <= index <= len(schedule()), "slot out of range")
    check_freeze()
    for previous in range(1, index):
        audit(previous)
    run = ROOT / str(index)
    run.mkdir(parents=True, exist_ok=False)
    name = schedule()[index-1]
    started = time.monotonic()
    result = dict(status="interrupted", reward=None, task=name, start=datetime.now(timezone.utc).isoformat())
    try:
        shutil.copyfile(FREEZE, run / "protocol.json")
        (run / "wire").mkdir()
        task = TASKS / name
        recorded = collect(task, run)
        check_freeze()
        require(recorded == replay(task, run), "replay mismatch")
        result.update(recorded, **read(run / "timing.json"))
    except Exception as error:
        result.update(status="infrastructure", error=type(error).__name__, detail=str(error)[:300])
        raise
    finally:
        result.update(seconds=time.monotonic()-started, hashes=hashes(run))
        write(run / "result.json", result)
    return result


def paired_results(rows):
    require(len(rows) == len(schedule()) and [r["task"] for r in rows] == schedule(), "incomplete series")
    require(len({r["session"] for r in rows}) == len(rows), "session reuse")
    by_task = {r["task"]: r for r in rows}
    pairs = {}
    for key in DESIGNS:
        a, b = (by_task[key+"/"+v] for v in ("edge", "hole"))
        pairs[key] = dict(edge=a["reward"], hole=b["reward"],
                          recall_delta=b["squares"]["recall"]-a["squares"]["recall"])
    return dict(pairs=pairs,
                edge_only=sum(p["edge"] > p["hole"] for p in pairs.values()),
                hole_only=sum(p["hole"] > p["edge"] for p in pairs.values()),
                edge_passes=sum(p["edge"] for p in pairs.values()),
                hole_passes=sum(p["hole"] for p in pairs.values()),
                mean_reward_delta=sum(p["hole"]-p["edge"] for p in pairs.values())/len(pairs),
                mean_recall_delta=sum(p["recall_delta"] for p in pairs.values())/len(pairs),
                total_tokens=sum(r["usage"]["total_tokens"] for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    slots = range(1, len(schedule())+1)
    mode.add_argument("--freeze", action="store_true", help="Create once, never overwrite")
    mode.add_argument("--audit", type=int, choices=slots)
    mode.add_argument("--report", action="store_true")
    mode.add_argument("--live", type=int, choices=slots, help="One separately approved slot only")
    args = parser.parse_args()
    if args.freeze:
        data = settings()
        with FREEZE.open("x", encoding="utf8") as out:
            json.dump(data, out, indent=2, sort_keys=True)
    if not args.live:
        check_freeze()
    if args.live:
        print(attempt(args.live))
    elif args.audit:
        print(audit(args.audit))
    elif args.report:
        rows = [audit(i) for i in slots]
        report = paired_results(rows)
        for i, row in enumerate(rows, 1):
            row.pop("hashes")
            row["strict"] = read(ROOT / str(i) / "score.json")["strict"]
        print(json.dumps(dict(summary=report, attempts=rows), indent=2))
    else:
        print("Offline verification passed", digest(FREEZE))
        for index, task in enumerate(schedule(), 1):
            print(index, task)
