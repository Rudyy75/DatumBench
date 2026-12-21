"""Frozen ACP replication. The default command verifies files offline."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from uuid import UUID

from acp_smoke import Client, DENY, isolate, verify_model
from cad_stdio import image, reject_constant, unique
from environment import Environment
from episode import COUNTERS, events, read, record, replay, write
from pilot import MODEL, TASK, lines, local, protocol, quota, require
from policy import check_task
from prepare import digest, load_task

ROOT = Path("runs/hydrogen-acp-v2")
FREEZE = Path("protocol-acp-v2.json")
VERSION = "1.6.1"
RULES = (
    "Read the inline drawing. Work in the same persistent CAD document throughout. "
    "Do not call external tools or access files. Return one JSON action object or "
    'a batch {"actions":[{"action":"..."}]}. Each action needs the action name and exactly '
    "the listed fields. Use [x,y] points, numeric millimetres, positive radii and entity IDs "
    "from results. Rectangle lower and upper are opposite corners. Polyline points are distinct "
    "vertices without a repeated closing point. Actions without listed parameters take none. "
    "Each reply consumes one turn. A malformed reply costs one operation. Oversized batches "
    "are rejected and charged in full. Render returns inline images in operation order. "
    'Finish with {"action":"submit"}. You may add a string field "uncertainties" to the '
    'outer object. If the input image is unavailable, return {"error":"image_unavailable"}.'
)
FORMAT = 'Invalid response. Send one JSON action or {"actions":[...]} without duplicate or conflicting fields.'
USAGE = dict(zip(COUNTERS, ("inputTokens", "outputTokens", "thoughtTokens", "cachedReadTokens", "totalTokens")))


def action(text):
    # Permit prose around a single object, never extract an action from an array.
    start, end = text.find("{"), text.rfind("}")
    require(0 <= start < end and not any(c in text[:start]+text[end+1:] for c in "[]{}"), "expected one object")
    text = text[start:end+1]
    data = json.loads(text, object_pairs_hook=unique, parse_constant=reject_constant)
    require(isinstance(data, dict), "expected object")
    require(isinstance(data.pop("uncertainties", ""), str), "invalid uncertainty")
    if data == {"error": "image_unavailable"}:
        raise RuntimeError("image_unavailable")
    if "actions" in data:
        batch = data["actions"]
        require(len(data) == 1 and isinstance(batch, list) and batch, "invalid batch")
    else:
        batch = [data]
    require(all(isinstance(a, dict) and isinstance(a.get("action"), str)
                and "actions" not in a for a in batch), "ambiguous action")
    json.dumps(data, allow_nan=False)
    return data.get("actions", data)


def response(text, cid, total):
    require(text, "missing_response")
    try:
        parsed = action(text)
    except (ValueError, RecursionError):
        parsed = None
    return dict(model=MODEL, conversation_id=cid, usage=total, action=parsed,
                format_error=parsed is None, raw=text)


def blocks(obs, correction=False):
    if "drawing" in obs:
        public = {k: v for k, v in obs.items() if k != "drawing"}
        return [dict(type="text", text=RULES+"\n"+json.dumps(public, sort_keys=True)), image(obs["drawing"])]
    attachments = []
    results = []
    for item in obs["results"]:
        entry = item.copy()
        if "image" in entry:
            attachments.append(image(entry.pop("image")))
            entry["image_index"] = len(attachments)
        results.append(entry)
    body = dict(results=results, turns_remaining=obs["turns_remaining"])
    if correction:
        body["format_error"] = FORMAT
    return [dict(type="text", text=json.dumps(body, sort_keys=True)), *attachments]


def advance(previous, usage):
    require(isinstance(usage, dict), "missing_usage")
    total = {}
    for key, field in USAGE.items():
        n = usage.get(field)
        require(type(n) is int and n >= 0, "missing_usage")
        total[key] = previous[key]+n
    return total


def run_session(task, run, client, work, *, offline):
    state = client.open(work)
    require(client.version == VERSION, "version_mismatch")
    cid = str(UUID(client.session))
    require(cid == client.session, "session_mismatch")
    write(run.parent / (cid+".session"), run.name)
    client.select(state)
    total = dict.fromkeys(COUNTERS, 0)
    malformed = False

    def agent(obs):
        nonlocal total, malformed
        require(client.selected and client.model == MODEL and not list(work.iterdir()), "unsafe_session")
        text = client.call("session/prompt", dict(sessionId=cid, prompt=blocks(obs, malformed)))
        require(not list(work.iterdir()), "workspace_changed")
        total = advance(total, client.usage)
        reply = response(text, cid, total)
        malformed = reply["format_error"]
        return reply

    return record(task, run / "episode", agent, model=MODEL, plate=True, offline=offline)


def frozen_settings():
    agy = shutil.which("agy")
    require(agy, "missing agy executable")
    settings = protocol(TASK, agy)
    settings.pop("flags")
    settings.pop("tools")
    for key in ("drawing", "reference"):
        settings["task"].pop(key)
    public, _, _ = load_task(TASK)
    env = Environment()
    try:
        obs = env.start(public)
        settings["prompt"] = blocks(obs)[0]["text"]
    finally:
        env.close()
    files = ["acp_pilot.py", "acp_smoke.py", "acp_probe.py", "pilot.py", "cad_stdio.py",
             "episode.py", "environment.py", "prepare.py", "policy.py", "grade.py", "requirements.txt"]
    settings["sources"] = {name: sha256(Path(name).read_text(encoding="utf8").encode()).hexdigest()
                           for name in files}
    settings["packages"] = Path("requirements.txt").read_text().splitlines()
    for pin in settings["packages"]:
        name, expected = pin.split("==")
        require(version(name) == expected, "dependency mismatch: "+name)
    settings.update(revision=2, transport="agy acp stdio v1, direct PNG blocks, one session per attempt",
                    cli_version=VERSION, tools=[], deny=DENY, concurrency=1, seed=0,
                    configuration=dict(model="gemini-4-hydrogen", thought_level="high", mode="default"),
                    flags=["--stdio", "--disable-telemetry", "--sandbox", "--include-default-customizations=false"],
                    accounting="Add per-prompt ACP usage once, including reported totalTokens. No resumes or retries.",
                    scoring="Track A exclusive 0.05 mm, Track B inclusive 0.05 mm. Truncation scores zero.",
                    attempt_policy="Three new trials. Stop on infrastructure error. Inspect first run before continuing.",
                    previous="Original MCP attempt excluded due to image access failure. No pooling.",
                    rendering="Page 1 RGB 3300x2550 at 300 dpi, Matplotlib 2400x1500 at 200 dpi",
                    parsing="One JSON object, optional fence or prose, no aliases. Invalid format charged one op.",
                    input_failure="Explicit image_unavailable is ungraded. Unexpected tools stop the session.")
    return settings


def check_freeze():
    require(read(FREEZE) == frozen_settings(), "frozen protocol changed")


def verify_session(task, run):
    """Connect the raw ACP transcript to the deterministic CAD replay."""
    wire = run / "wire"
    stored = run / "episode"
    turns = events(stored)
    manifest = read(stored / "manifest.json")
    require(manifest["model"] == MODEL, "identity_mismatch")
    history = lines(wire / "events.jsonl")
    replies = {}
    chunks = []
    cid = None
    for msg in history:
        if "method" in msg:
            require("id" not in msg, "unexpected server request")
            if msg["method"] != "session/update":
                continue
            params = msg["params"]
            require(params["sessionId"] == cid, "session_mismatch")
            update = params["update"]
            kind = update["sessionUpdate"]
            require(kind not in ("tool_call", "tool_call_update"), "unexpected tool")
            if kind == "config_option_update" and 4 in replies:
                verify_model(update, MODEL)
            if kind == "agent_message_chunk":
                chunks.append(update["content"]["text"])
            continue
        n = msg["id"]
        require(n == len(replies)+1, "unexpected ACP response")
        replies[n] = (msg["result"], "".join(chunks).strip())
        chunks.clear()
        if n == 2:
            cid = msg["result"]["sessionId"]
    require(replies[1][0]["agentInfo"]["version"] == VERSION, "version_mismatch")
    require(read(wire / "request-2.json")["params"]["mcpServers"] == [], "unexpected servers")
    for i, (key, value) in enumerate((("model", "gemini-4-hydrogen"), ("thought_level", "high")), 3):
        request = read(wire / f"request-{i}.json")
        require(request["method"] == "session/set_config_option" and
                request["params"] == dict(sessionId=cid, configId=key, value=value), "configuration mismatch")
    verify_model(replies[4][0], MODEL)
    require(len(turns) % 2 == 0 and len(replies) == 4+len(turns)//2, "incomplete transcript")
    obs = dict(manifest["interface"], prompt=(stored / "prompt.txt").read_text(encoding="utf8"),
               drawing=(stored / "drawing.png").read_bytes())
    total = dict.fromkeys(COUNTERS, 0)
    malformed = False
    for i in range(0, len(turns), 2):
        n = i//2+5
        req = read(wire / f"request-{n}.json")
        expected = dict(sessionId=cid, prompt=blocks(obs, malformed))
        require(req == dict(method="session/prompt", id=n, jsonrpc="2.0", params=expected), "prompt mismatch")
        reply, text = replies[n]
        require(reply["stopReason"] == "end_turn", "incomplete turn")
        total = advance(total, reply["usage"])
        reply = response(text, cid, total)
        malformed = reply["format_error"]
        require(turns[i]["response"] == reply, "response mismatch")
        obs = turns[i+1]
        for item in obs["results"]:
            if "screenshot" in item:
                name = item.pop("screenshot")
                require(Path(name).name == name, "bad render path")
                item["image"] = (stored / name).read_bytes()
    return replay(task, stored)


def hashes(run):
    return {p.relative_to(run).as_posix(): digest(p) for p in run.rglob("*")
            if p.is_file() and p != run / "result.json"}


def audit(run):
    check_freeze()
    summary = read(run / "result.json")
    require(summary["hashes"] == hashes(run), "artifact changed")
    require(read(run / "protocol.json") == read(FREEZE), "protocol changed")
    require(summary["status"] in ("submitted", "truncated"), "incomplete or excluded trial")
    result = read(run / "episode/result.json")
    require(all(summary[k] == result[k] for k in ("usage", "turns", "operations")), "accounting mismatch")
    require(summary["session"] == events(run / "episode")[0]["response"]["conversation_id"], "session mismatch")
    require(not (run / "episode/cleanup.json").exists(), "cleanup failure")
    for name in ("before.json", "after.json"):
        quota(read(run / name))
    require(verify_session(TASK, run) == dict(status=summary["status"], reward=summary["reward"]),
            "replay mismatch")
    return summary["status"], summary["reward"]


def attempt(index):
    require(index in (1, 2, 3), "trial outside frozen protocol")
    check_freeze()
    for i in range(1, index):
        audit(ROOT / str(i))
    run = ROOT / str(index)
    run.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(FREEZE, run / "protocol.json")
    wire = run / "wire"
    wire.mkdir()
    summary = dict(status="interrupted", reward=None, start=datetime.now(timezone.utc).isoformat())
    start = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="acp-") as folder:
            work, env, cmd = isolate(Path(folder), run / "isolation.json")

            def usage(name):
                data = json.loads(local([cmd[0], "usage", "--json"], work, env))
                write(run / name, data)
                return quota(data)

            require(min(usage("before.json").values()) > 0, "quota_exhausted")
            check_freeze()
            proc = subprocess.Popen(cmd, env=env, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, encoding="utf8")
            timer = threading.Timer(1800, proc.kill)
            timer.start()
            try:
                client = Client(proc, wire, MODEL)
                result = run_session(TASK, run, client, work, offline=False)
                require(result["reward"] is not None, result["status"])
                require(not list(work.iterdir()), "workspace_changed")
                require(not (run / "episode/cleanup.json").exists(), "cleanup failure")
                require(not timer.finished.is_set(), "episode timeout")
            finally:
                timer.cancel()
                try:
                    proc.stdin.close()
                    proc.wait(timeout=10)
                except (OSError, subprocess.TimeoutExpired):
                    proc.kill()
                    proc.wait()
                finally:
                    usage("after.json")
            require(proc.returncode == 0, "cli_crash")
        check_freeze()
        verified = verify_session(TASK, run)
        summary.update(verified, session=client.session, usage=result["usage"], turns=result["turns"],
                       operations=result["operations"])
    except Exception as exc:
        summary.update(status="infrastructure", error=type(exc).__name__, detail=str(exc)[:300])
        raise
    finally:
        summary.update(seconds=time.monotonic()-start, hashes=hashes(run))
        write(run / "result.json", summary)
    print(summary["status"], summary["reward"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true", help="Write a new protocol offline, never overwrite")
    mode.add_argument("--audit", type=int, choices=(1, 2, 3))
    mode.add_argument("--live", type=int, choices=(1, 2, 3), help="One separately authorized attempt")
    args = parser.parse_args()
    if args.live:
        attempt(args.live)
    elif args.audit:
        print(audit(ROOT / str(args.audit)))
    else:
        print(check_task(TASK))
        if args.freeze:
            settings = frozen_settings()
            with FREEZE.open("x", encoding="utf8", newline="\n") as f:
                json.dump(settings, f, indent=2, sort_keys=True)
                f.write("\n")
        check_freeze()
        print("Offline verification passed", digest(FREEZE))
