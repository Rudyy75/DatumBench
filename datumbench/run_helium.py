"""Run the frozen controlled_v1 tasks on gemini-helium-high without modifying frozen files."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from uuid import UUID

SOURCE = Path(__file__).resolve().parent
REPO = SOURCE.parent
if str(SOURCE) not in sys.path:
    sys.path.insert(0, str(SOURCE))

from acp_pilot import VERSION, action, advance, blocks, hashes
from acp_smoke import Client, isolate
from controlled import balances, paired_results, schedule, square_metrics
from development import Environment
from episode import COUNTERS, check_response, geometry, read, write
from pilot import LIMITS, local, require
from prepare import digest, load_task

MODEL = "gemini-helium-high"
ROOT = REPO / "runs/controlled_v1_helium"
TASKS = REPO / "tasks/controlled_v1"
BASE_FREEZE = SOURCE / "protocol-controlled-v1.json"


class HeliumClient(Client):
    def __init__(self, proc, run):
        # shortcut: reuse frozen Client transport without editing acp_smoke.py's allowlist
        super().__init__(proc, run, "gemini-4-hydrogen-high")
        self.model = MODEL


def helium_response(text, cid, total):
    require(text, "missing_response")
    try:
        parsed = action(text)
    except (ValueError, RecursionError):
        parsed = None
    return dict(model=MODEL, conversation_id=cid, usage=total, action=parsed,
                format_error=parsed is None, raw=text)


def verify_base():
    plan = read(BASE_FREEZE)
    for name, checksum in plan["sources"].items():
        require(sha256((SOURCE / name).read_text(encoding="utf8").encode()).hexdigest() == checksum,
                f"frozen source changed: {name}")
    agy = shutil.which("agy")
    require(agy and digest(Path(agy)) == plan["agy_sha256"], "CLI changed")
    return plan


def slot_protocol(plan):
    return dict(plan, study="controlled_v1_helium", model=MODEL,
                base_protocol_sha256=digest(BASE_FREEZE),
                runner_sha256=digest(Path(__file__)))


def session(task, run, client, work, plan, *, replay=False):
    state = client.open(work)
    cid = client.session
    require(client.version == VERSION and str(UUID(cid)) == cid, "version or session mismatch")
    if not replay:
        write(run.parent / (cid + ".session"), run.name)
    client.select(state)
    total = dict.fromkeys(COUNTERS, 0)
    malformed = False
    renders = invalid = errors = 0
    env = Environment()
    try:
        obs, _ = env.reset(task)
        prompt = blocks(obs)
        entry = plan["tasks"][task.resolve().relative_to(TASKS.resolve()).as_posix()]
        require(prompt[0]["text"] == plan["prompt"]
                and sha256(obs["drawing"]).hexdigest() == entry["png_sha256"]
                and env.tolerance == entry["tolerance_mm"]
                and digest(env.reference) == entry["reference_sha256"], "wrong input")
        with (run / "turns.jsonl").open("x", encoding="utf8") as log:
            for turn in range(1, env.turns + 1):
                require(client.selected and client.model == MODEL and not list(work.iterdir()), "unsafe session")
                begin = time.monotonic()
                text = client.call("session/prompt", dict(sessionId=cid, prompt=prompt))
                require(time.monotonic() - begin <= LIMITS["response_seconds"], "response timeout")
                require(not list(work.iterdir()), "workspace changed")
                reply = helium_response(text, cid, advance(total, client.usage))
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
                                turns=turn, operations=env.public["operations"] - env.remaining, usage=total,
                                renders=renders, rejected=invalid, malformed=errors, squares=squares)
    finally:
        try:
            if env.workspace and env.path.exists():
                shutil.copyfile(env.path, run / ("submission.dxf" if env.done else "unsubmitted.dxf"))
        finally:
            env.close()


def replay_slot(task, run, plan):
    wire = run / "wire"
    with tempfile.TemporaryDirectory() as tmp, (wire / "events.jsonl").open(encoding="utf8") as stream:
        dest = Path(tmp)
        work = dest / "empty"
        work.mkdir()
        (dest / "wire").mkdir()
        with open(os.devnull, "w", encoding="utf8") as sink, redirect_stdout(sink):
            client = HeliumClient(SimpleNamespace(stdin=sink, stdout=stream), dest / "wire")
            result = session(task, dest, client, work, plan, replay=True)
        original = read(wire / "request-2.json")
        require(original["params"]["cwd"] == read(run / "isolation.json")["cwd"], "wrong workspace")
        original["params"]["cwd"] = str(work)
        require(original == read(dest / "wire/request-2.json"), "session request mismatch")
        for file in [*wire.iterdir(), run / "score.json", run / "turns.jsonl"]:
            if file.name != "request-2.json":
                require(digest(file) == digest(dest / file.relative_to(run)), "replay mismatch: " + file.name)
        require(set(f.name for f in wire.iterdir()) == set(f.name for f in (dest / "wire").iterdir()),
                "request set mismatch")
        for name in ("submission.dxf", "unsubmitted.dxf"):
            a, b = run / name, dest / name
            require(a.exists() == b.exists() and (not a.exists() or geometry(a) == geometry(b)), "DXF changed")
        return result


def collect(task, run, plan):
    with tempfile.TemporaryDirectory(prefix="datum-he-") as tmp:
        work, env, cmd = isolate(Path(tmp), run / "isolation.json")

        def snapshot(name):
            data = json.loads(local([cmd[0], "usage", "--json"], work, env))
            write(run / name, data)
            return balances(data)

        require(min(snapshot("before.json").values()) > 0, "quota exhausted")
        require(digest(Path(cmd[0])) == plan["agy_sha256"], "CLI changed")
        proc = subprocess.Popen(cmd, env=env, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True, encoding="utf8")
        started = time.monotonic()
        timer = threading.Timer(LIMITS["seconds"], proc.kill)
        timer.start()
        try:
            result = session(task, run, HeliumClient(proc, run / "wire"), work, plan)
            elapsed = time.monotonic() - started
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
    plan = verify_base()
    run = ROOT / str(index)
    name = schedule()[index - 1]
    result = read(run / "result.json")
    require(result["status"] in ("submitted", "truncated"), "incomplete or excluded attempt")
    require(result["task"] == name and result["hashes"] == hashes(run), "changed artifacts")
    require(read(run / "protocol.json") == slot_protocol(plan), "changed protocol")
    cid = result["session"]
    require(str(UUID(cid)) == cid and read(ROOT / (cid + ".session")) == run.name, "session mismatch")
    require(read(run / "timing.json")["session_seconds"] == result["session_seconds"], "timing mismatch")
    require(min(balances(read(run / "before.json")).values()) > 0, "invalid initial balance")
    balances(read(run / "after.json"))
    verified = replay_slot(TASKS / name, run, plan)
    require(all(result[k] == v for k, v in verified.items()), "result mismatch")
    return result


def attempt(index):
    slots = range(1, len(schedule()) + 1)
    require(index in slots, "slot out of range")
    plan = verify_base()
    ROOT.mkdir(parents=True, exist_ok=True)
    run = ROOT / str(index)
    run.mkdir(parents=True, exist_ok=False)
    name = schedule()[index - 1]
    started = time.monotonic()
    result = dict(status="interrupted", reward=None, task=name, model=MODEL,
                  start=datetime.now(timezone.utc).isoformat())
    try:
        write(run / "protocol.json", slot_protocol(plan))
        (run / "wire").mkdir()
        task = TASKS / name
        recorded = collect(task, run, plan)
        require(recorded == replay_slot(task, run, plan), "replay mismatch")
        result.update(recorded, **read(run / "timing.json"))
    except Exception as error:
        result.update(status="infrastructure", error=type(error).__name__, detail=str(error)[:300])
        raise
    finally:
        result.update(seconds=time.monotonic() - started, hashes=hashes(run))
        write(run / "result.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    slots = range(1, len(schedule()) + 1)
    mode.add_argument("--live", type=int, choices=slots, help="Run one slot on " + MODEL)
    mode.add_argument("--audit", type=int, choices=slots)
    mode.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.live:
        print(json.dumps(attempt(args.live), indent=2))
    elif args.audit:
        print(json.dumps(audit(args.audit), indent=2))
    elif args.report:
        rows = [audit(i) for i in slots]
        report = paired_results(rows)
        for i, row in enumerate(rows, 1):
            row.pop("hashes")
            row["strict"] = read(ROOT / str(i) / "score.json")["strict"]
        print(json.dumps(dict(summary=report, attempts=rows), indent=2))
    else:
        plan = verify_base()
        for name in schedule():
            public, ref, tol = load_task(TASKS / name)
            entry = plan["tasks"][name]
            require(digest(ref) == entry["reference_sha256"] and tol == entry["tolerance_mm"], "task mismatch")
        print("Offline verification passed for", MODEL, "against", digest(BASE_FREEZE))
        for i, task in enumerate(schedule(), 1):
            print(f"{i:>2}  {task}")
