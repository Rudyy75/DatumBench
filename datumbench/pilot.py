"""One frozen Fluxpad attempt at a time. Only --live starts inference."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from uuid import UUID, uuid4

from cad_stdio import TOOLS, unique, reject_constant
from episode import COUNTERS, events, geometry, read, record, replay, write
from policy import check_task
from prepare import digest, load_task

MODEL = "gemini-4-hydrogen-high"
TASK = Path("tasks/fluxpad_offline")
ROOT = Path("runs/hydrogen-pilot")
PROMPT = ("Use only the datum MCP server through call_mcp_tool. First call drawing with {}. "
          "Read its image and instructions. Use cad with an actions array of objects, each with "
          "an action field and its named parameters. Work in the same document until submit. "
          "Use batches. Render for visual feedback as needed. Do not use other tools. "
          "After submission, state any uncertain dimensions and stop. If the image is unavailable, "
          "stop and report it. Never guess an unavailable image.")
PERMISSIONS = dict(allow=["mcp(datum/drawing)", "mcp(datum/cad)"],
                   deny=[f"{name}(*)" for name in ("read_file", "write_file", "command",
                                                    "read_url", "execute_url", "download_url")])
SETTINGS = dict(permissions=PERMISSIONS, allowNonWorkspaceAccess=False)
FLAGS = ["--no-server", "--sandbox", "--settings", json.dumps(SETTINGS), "--model", MODEL]
LIMITS = dict(responses=60, seconds=1800, response_seconds=360, tokens=2_000_000)
SOURCES = ("pilot.py", "cad_stdio.py", "gate.py", "environment.py", "episode.py", "prepare.py",
           "policy.py", "grade.py", "requirements.txt")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def protocol(task, agy):
    public, ref, _ = load_task(task)
    manifest = read(task / "task.json")
    require(digest(Path(manifest["drawing"])) == manifest["drawing_sha256"], "drawing_changed")
    require(digest(ref) == "c36b5624e66f462ed18836080baf2aa117e320047585e6d3df9da27890bb0040"
            and manifest["png_sha256"] == "37363d3184a0d96f0af24746c83317fd5359b0321da49c328a511d246ed9ae49",
            "pilot_asset_mismatch")
    require((public["turns"], public["operations"], public["batch"], manifest["tolerance_mm"])
            == (60, 300, 32, 0.05), "pilot_parameters")
    return dict(trials=3, model=MODEL, flags=FLAGS, prompt=PROMPT, tools=TOOLS, task=manifest,
                limits=LIMITS, sources={p: digest(Path(p)) for p in SOURCES},
                agy_sha256=digest(Path(agy)), python=sys.version, raster="300 dpi RGB", render="2400x1500",
                reward="strict binary, explicit submit only, report published comparison separately",
                exclusions="Exclude infrastructure, identity, isolation, accounting and replay errors. No replacement.",
                caveat="Replication only. Unit note conflicts with DXF. Recess, radii and rounded opening ambiguous.")


def stage(root, public):
    work = root / "empty"
    work.mkdir()
    profile = root / "profile"
    config = profile / ".gemini/config"
    config.mkdir(parents=True)
    backend = root / "backend"
    backend.mkdir()
    for name in ("cad_stdio.py", "environment.py", "gate.py"):
        shutil.copy(name, backend)
    write(backend / "public.json", {k: v for k, v in public.items() if k != "drawing"})
    (backend / "drawing.png").write_bytes(public["drawing"])
    env = {k: os.environ[k] for k in ("SystemRoot", "PATH", "COMSPEC", "PATHEXT")}
    env.update(dict.fromkeys(("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP",
                              "MPLCONFIGDIR", "XDG_CACHE_HOME"), str(profile)))
    gate = [sys.executable, "-I", str(backend / "gate.py"), "pilot"]
    hook = dict(type="command", command=subprocess.list2cmdline(gate))
    write(config / "hooks.json", {"limit": {"PreToolUse": [{"matcher": ".*", "hooks": [hook]}]}})
    code = ("import sys,pathlib; p=pathlib.Path(sys.argv[1]); sys.path.insert(0,str(p)); "
            "import cad_stdio; cad_stdio.serve(p,p,public_only=True)")
    server = [sys.executable, "-I", "-c", code, str(backend)]
    write(config / "mcp_config.json", {"mcpServers": {"datum": dict(command=server[0], args=server[1:], eager=True)}})
    return work, env, gate, server


def isolation(work, env, gate):
    for name, server, tool, expected in [
            ("view_file", "", "", "deny"), ("write_to_file", "", "", "deny"),
            ("run_command", "", "", "deny"), ("search_web", "", "", "deny"),
            ("invoke_subagent", "", "", "deny"), ("call_mcp_tool", "other", "cad", "deny"),
            ("call_mcp_tool", "datum", "grade", "deny"), ("call_mcp_tool", "datum", "drawing", "allow"),
            ("call_mcp_tool", "datum", "cad", "allow")]:
        call = dict(name=name, args=dict(ServerName=server, ToolName=tool))
        reply = subprocess.check_output(gate, cwd=work, env=env, timeout=10, text=True,
                                        input=json.dumps(dict(toolCall=call)))
        require(json.loads(reply)["decision"] == expected, "gate_failure")
    Path(gate[2]).with_suffix(".jsonl").rename(work.parent / "preflight.jsonl")
    require(not list(work.iterdir()), "workspace_not_empty")


def quota(data):
    require(data.get("status") == "SUCCESS", "quota_unavailable")
    buckets = {b["window"]: b["remaining_fraction"] for group in data["command"]["data"]["groups"]
               if group["name"] == "Gemini Models" for b in group["buckets"]}
    require({"5h", "weekly"} <= buckets.keys(), "quota_unavailable")
    return buckets


def lines(path):
    return [json.loads(s, object_pairs_hook=unique, parse_constant=reject_constant)
            for s in path.read_text(encoding="utf8").splitlines()]


class Session:
    def __init__(self, work):
        self.work = work
        self.cid = None
        self.calls = []
        self.usage = dict.fromkeys(COUNTERS, 0)
        self.turns = 0
        self.finished = False

    def accept(self, event):
        kind = event["event"]
        data = event.get(kind, {})
        require(not self.finished, "events_after_result")
        if kind == "init":
            require(not self.cid and data["model"] == MODEL, "identity_mismatch")
            require(Path(data["cwd"]) == self.work and data["permission_mode"] == "request-review",
                    "isolation_mismatch")
            self.cid = str(UUID(event["conversation_id"]))
            return
        if kind == "result" and data.get("status") != "SUCCESS":
            reason = str(data.get("error", "")).lower()
            for word, label in [("quota", "quota_exhausted"), ("auth", "authentication_failure"),
                                ("timeout", "timeout")]:
                if word in reason:
                    raise ValueError(label)
            raise ValueError("transport_error")
        require(self.cid and data.get("conversation_id", event.get("conversation_id")) == self.cid,
                "session_mismatch")
        require(data.get("model", MODEL) == MODEL, "identity_mismatch")
        if kind == "result":
            require(all(data["usage"].get(k) == self.usage[k] for k in COUNTERS), "usage_mismatch")
            self.finished = True
            return
        require(kind == "step_update", "unknown_event")
        if data.get("step_type") == "tool":
            require(data.get("tool_name") == "call_mcp_tool", "unexpected_tool")
            require(data["state"] != "ERROR", "tool_error")
            if data["state"] == "DONE":
                params = data["tool_info"]["parameters"]
                require(params["ServerName"] == "datum" and params["ToolName"] in ("drawing", "cad"),
                        "unexpected_tool")
                self.calls.append((params, self.usage.copy()))
        if data.get("step_type") == "agent_response" and data.get("state") == "DONE":
            self.turns += 1
            for key in COUNTERS:
                n = data.get("usage", {}).get(key)
                require(type(n) is int and n >= 0, "missing_usage")
                self.usage[key] += n
            require(self.usage["total_tokens"] <= LIMITS["tokens"], "token_limit")
            require(self.turns <= LIMITS["responses"], "response_limit")


def stream(proc, run, session):
    pending = queue.Queue()

    def reader():
        for line in proc.stdout:
            pending.put(line)
        pending.put(None)

    threading.Thread(target=reader, daemon=True).start()
    start = last = time.monotonic()
    with (run / "agy.jsonl").open("xb") as out, (run / "timing.jsonl").open("x") as timing:
        while True:
            timeout = min(start+LIMITS["seconds"], last+LIMITS["response_seconds"])-time.monotonic()
            try:
                line = pending.get(timeout=max(0, timeout))
            except queue.Empty:
                raise TimeoutError("response_timeout") from None
            if line is None:
                break
            if timeout <= 0:
                raise TimeoutError("response_timeout")
            out.write(line)
            out.flush()
            event = json.loads(line, object_pairs_hook=unique, parse_constant=reject_constant)
            first = session.cid is None
            turns = session.turns
            session.accept(event)
            if first:
                write(run.parent / (session.cid+".session"), run.name)
            if session.turns != turns:
                last = time.monotonic()
            print(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(), turns=session.turns,
                                  usage=session.usage)), file=timing, flush=True)
            require(time.monotonic()-start <= LIMITS["seconds"], "episode_timeout")
    require(proc.wait(timeout=10) == 0, "cli_crash")
    require(session.finished, "missing_result")


def evaluate(task, run, session):
    backend = run / "backend"
    require((backend / "calls.jsonl").is_file(), "no_drawing_received")
    requests = lines(backend / "calls.jsonl")
    require(session.finished and session.calls and len(requests) == len(session.calls), "missing_call")
    require(lines(backend / "gate.jsonl") == [p["ToolName"] for p, _ in session.calls], "gate_mismatch")
    replies = []
    for i, (request, (params, usage)) in enumerate(zip(requests, session.calls)):
        tool = request["params"]
        require(tool["_meta"]["antigravity.google/conversation_id"] == session.cid, "session_mismatch")
        require(tool["name"] == params["ToolName"] == ("cad" if i else "drawing"), "tool_mismatch")
        require(tool.get("arguments", {}) == params.get("Arguments", {}), "arguments_mismatch")
        if i:
            replies.append(dict(model=MODEL, conversation_id=session.cid, usage=usage,
                                action=tool["arguments"]["actions"]))
    stored = run / "reconstruction"
    source = iter(replies)
    result = record(task, stored, lambda _: next(source, None), plate=True, model=MODEL)
    turns = [e for e in events(stored) if "results" in e]
    outputs = lines(backend / "outputs.jsonl") if replies else []
    require(len(turns) == len(outputs) == len(replies), "transition_count")
    for step, actual in zip(turns, outputs):
        for item in step["results"]:
            if "screenshot" in item:
                from cad_stdio import image
                name = item.pop("screenshot")
                require(digest(backend / name) == digest(stored / name), "render_mismatch")
                item["image"] = image((stored / name).read_bytes())
        require(actual == dict(results=step["results"], turns_remaining=step["turns_remaining"]),
                "feedback_mismatch")
    require(digest(backend / "drawing.png") == digest(stored / "drawing.png"), "drawing_mismatch")
    if result["status"] == "submitted":
        require(geometry(backend / "submission.dxf") == geometry(stored / "submission.dxf"), "geometry_mismatch")
        from grade import grade, published_plate
        _, ref, tol = load_task(task)
        actual = grade(ref, backend / "submission.dxf", tol)
        actual["comparison"] = published_plate(ref, backend / "submission.dxf")
        require(actual == read(stored / "score.json"), "score_mismatch")
        replay(task, stored)
        return dict(status="submitted", reward=result["reward"], comparison=actual["comparison"])
    if result["status"] == "truncated":
        replay(task, stored)
        return dict(status="truncated", reward=0, comparison=False)
    require(result["status"] == "missing_response" and replies, "missing_cad_actions")
    return dict(status="unsubmitted", reward=0, comparison=False)


def local(cmd, work, env):
    return subprocess.check_output(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                   text=True, encoding="utf8", timeout=80)


def preflight(agy, root, task, run):
    public, _, _ = load_task(task)
    work, env, gate, server = stage(root, public)
    isolation(work, env, gate)
    version = local([agy, "--version"], work, env).strip()
    require(version == "1.6.1", "unexpected_cli_version")
    report = json.loads(local([agy, *FLAGS, "-p", "/permissions", "--output-format", "json"], work, env))
    require(report["command"]["name"] == "permissions" and not report["num_turns"], "preflight_failure")
    rules = report["command"]["data"]["permissions"]
    require([r for r in rules if len(r)>1] == [dict(scope="global", **PERMISSIONS)], "permissions_mismatch")
    servers = local([agy, "mcp", "list"], work, env).strip().splitlines()
    require(len(servers) == 2 and servers[1].split()[:3] == ["datum", "stdio", "enabled"], "mcp_mismatch")
    require(not list(work.iterdir()), "unexpected_workspace_files")
    require(not (root / "backend/calls.jsonl").exists(), "unexpected_mcp_call")
    before = json.loads(local([agy, "usage", "--json"], work, env))
    write(run / "before.json", before)
    write(run / "isolation.json", dict(version=version, permissions=rules, server="datum",
                                        cwd=str(work), probes=lines(root / "preflight.jsonl")))
    require(min(quota(before).values()) > 0, "quota_exhausted")
    print("Preflight passed", version, quota(before), flush=True)
    return work, env


def attempt(task, run, agy, freeze):
    run.mkdir()
    write(run / "protocol.json", freeze)
    (run / "prompt.txt").write_text(PROMPT, encoding="utf8")
    temp = tempfile.TemporaryDirectory(prefix="datum-")
    root = Path(temp.name)
    session = None
    result = dict(status="interrupted", reward=None)
    started = time.monotonic()
    try:
        work, env = preflight(agy, root, task, run)
        require(protocol(task, agy) == freeze, "protocol_change")
        session = Session(work)
        cmd = [agy, *FLAGS, "--disable-slash-commands", "--print-timeout", "1800s",
               "--output-format", "stream-json", "-p", PROMPT]
        print("Starting", run, flush=True)
        with (run / "stderr.log").open("xb") as err:
            with subprocess.Popen(cmd, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=err) as proc:
                try:
                    stream(proc, run, session)
                finally:
                    if proc.poll() is None:
                        proc.kill()
        require(not list(work.iterdir()), "unexpected_workspace_files")
        shutil.copytree(root / "backend", run / "backend")
        require(protocol(task, agy) == freeze, "protocol_change")
        result = evaluate(task, run, session)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        result = dict(status="infrastructure", error=str(exc), reward=None)
        raise
    finally:
        try:
            if session is not None:
                result.update(conversation=session.cid, usage=session.usage, responses=session.turns)
                if not (run / "backend").exists():
                    shutil.copytree(root / "backend", run / "backend")
                try:
                    after = json.loads(local([agy, "usage", "--json"], work, env))
                    write(run / "after.json", after)
                    print("Remaining", quota(after), flush=True)
                except Exception as exc:
                    result["accounting_error"] = type(exc).__name__
            result["elapsed_seconds"] = time.monotonic()-started
            result["hashes"] = {p.relative_to(run).as_posix(): digest(p)
                                for p in run.rglob("*") if p.is_file()}
            write(run / "result.json", result)
            print(result, flush=True)
        finally:
            try:
                temp.cleanup()
            except OSError as error:
                write(run / "cleanup.json", type(error).__name__)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=int, choices=[1, 2, 3])
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    agy = shutil.which("agy")
    ROOT.mkdir(parents=True, exist_ok=True)
    current = protocol(TASK, agy)
    frozen = ROOT / "freeze.json"
    if not args.live:
        print(check_task(TASK), flush=True)
        check = ROOT / ("check-"+uuid4().hex)
        check.mkdir()
        with tempfile.TemporaryDirectory(prefix="datum-") as folder:
            preflight(agy, Path(folder), TASK, check)
        if args.freeze:
            write(frozen, current)
        return
    require(not args.freeze and current == read(frozen), "protocol_change")
    for i in range(1, args.live):
        previous = ROOT / str(i)
        result = read(previous / "result.json")
        require(result["reward"] is not None and "accounting_error" not in result
                and not (previous / "cleanup.json").exists(), "previous_failure")
        require(read(previous / "protocol.json") == current, "protocol_change")
        require(all(digest(previous / name) == expected for name, expected in result["hashes"].items()),
                "previous_run_changed")
    attempt(TASK, ROOT / str(args.live), agy, current)


if __name__ == "__main__":
    main()
