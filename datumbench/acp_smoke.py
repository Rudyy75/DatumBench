"""Full-resolution synthetic ACP transport check. No benchmark inputs."""
import io
import json
import os
from pathlib import Path
import queue
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont
import ezdxf

from acp_probe import prompt
from environment import Environment
from episode import read, write
from cad_stdio import unique, reject_constant
from pilot import lines, local, quota, require

MODEL = "gemini-4-hydrogen-low"
DENY = [x+"(*)" for x in ("read_file", "write_file", "command", "read_url", "execute_url", "download_url", "mcp")]
COLORS = ("red", "green", "blue", "purple")
QUESTIONS = [
    'Read the attached synthetic drawing directly. Do not use tools or files. Return only a JSON object '
    'with keys "code" (six digits as a string), "color" (red, green, blue or purple), and "action" '
    '(circle or rectangle, matching the shape). If unavailable, say unavailable. No guessing.',
    'Inspect this NEW attached CAD render directly. Do not use tools or files. Report the new six-digit '
    'code, the color of the small solid marker (red, green, blue or purple), and the large black outline '
    'shape (circle or rectangle). Return only JSON with string keys "code", "color", "shape". '
    'If unavailable, say unavailable. No guessing.'
]


def isolate(root, evidence=None):
    work = root / "empty"
    work.mkdir()
    profile = root / "profile"
    home = profile / ".gemini"
    settings = home / "antigravity-cli"
    settings.mkdir(parents=True)
    config = home / "config"
    config.mkdir()
    write(settings / "settings.json", dict(permissions=dict(deny=DENY), allowNonWorkspaceAccess=False))
    deny = subprocess.list2cmdline([sys.executable, "-I", "-c", "print('{\"decision\":\"deny\"}')"])
    write(config / "hooks.json", {"limit": {"PreToolUse": [
        {"matcher": ".*", "hooks": [dict(type="command", command=deny)]}]}})
    env = {k: os.environ[k] for k in ("SystemRoot", "PATH", "COMSPEC", "PATHEXT")}
    env.update(dict.fromkeys(("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"), str(profile)))
    agy = shutil.which("agy")
    report = json.loads(local([agy, "--sandbox", "--no-server", "-p", "/permissions",
                               "--output-format", "json"], work, env))
    rules = report["command"]["data"]["permissions"]
    require(not report["num_turns"] and [r for r in rules if len(r)>1] == [dict(scope="global", deny=DENY)],
            "permission mismatch")
    require(not list(work.iterdir()), "workspace not empty")
    if evidence is not None:
        write(evidence, dict(permissions=rules, cwd=str(work), empty=True))
    return work, env, [agy, "acp", "--stdio", "--disable-telemetry", "--sandbox",
                       "--include-default-customizations=false", "--gemini-dir", str(home)]


class Client:
    def __init__(self, proc, run, model=MODEL):
        require(model in (MODEL, "gemini-4-hydrogen-high"), "unexpected model")
        self.model = model
        self.proc = proc
        self.run = run
        self.incoming = queue.Queue()
        self.session = None
        self.serial = 0
        self.selected = False

        def pump():
            try:
                for line in proc.stdout:
                    self.incoming.put(line)
            finally:
                self.incoming.put(None)

        threading.Thread(target=pump, daemon=True).start()

    def call(self, method, params):
        if method == "session/prompt":
            require(self.selected and params["sessionId"] == self.session, "unsafe session")
            self.usage = None
        self.serial += 1
        request = dict(jsonrpc="2.0", id=self.serial, method=method, params=params)
        write(self.run / f"request-{self.serial}.json", request)
        print(json.dumps(request), file=self.proc.stdin, flush=True)
        deadline = time.monotonic() + (360 if method == "session/prompt" else 75)
        chunks = []
        while True:
            try:
                line = self.incoming.get(timeout=max(0, deadline-time.monotonic()))
            except queue.Empty:
                raise TimeoutError("ACP timeout") from None
            require(line is not None, "cli_crash")
            msg = json.loads(line, object_pairs_hook=unique, parse_constant=reject_constant)
            with (self.run / "events.jsonl").open("a", encoding="utf8") as log:
                print(json.dumps(msg), file=log)
            if "method" in msg:
                require("id" not in msg, "unexpected server request")
                data = msg.get("params", {})
                if self.session and msg["method"] == "session/update":
                    require(data.get("sessionId") == self.session, "session mismatch")
                update = data.get("update", {})
                kind = update.get("sessionUpdate")
                require(kind not in ("tool_call", "tool_call_update"), "unexpected tool")
                if self.selected and kind == "config_option_update":
                    verify_model(update, self.model)
                if kind == "agent_message_chunk":
                    chunks.append(update["content"]["text"])
                continue
            require(msg["id"] == self.serial, "response mismatch")
            if "error" in msg:
                message = str(msg["error"]).lower()
                if "quota" in message or "resource_exhausted" in message:
                    raise ValueError("quota_exhausted")
                if "auth" in message or "login" in message:
                    raise ValueError("authentication_failure")
                raise ValueError("ACP request failed")
            if method == "session/prompt":
                require(msg["result"]["stopReason"] == "end_turn", "incomplete response")
                self.usage = msg["result"].get("usage")
                return "".join(chunks).strip()
            return msg["result"]

    def open(self, work):
        init = self.call("initialize", dict(protocolVersion=1, clientCapabilities={},
                         clientInfo=dict(name="datumbench", version="1")))
        require(init["agentCapabilities"]["promptCapabilities"]["image"], "no inline image support")
        self.version = init["agentInfo"]["version"]
        data = self.call("session/new", dict(cwd=str(work), mcpServers=[]))
        self.session = data["sessionId"]
        require(self.session and not list(work.iterdir()), "session or isolation failure")
        return data

    def select(self, data):
        require(self.model in {m["modelId"] for m in data["models"]["availableModels"]}, "model unavailable")
        base, effort = self.model.rsplit("-", 1)
        for key, value in (("model", base), ("thought_level", effort)):
            data = self.call("session/set_config_option",
                             dict(sessionId=self.session, configId=key, value=value))
        verify_model(data, self.model)
        self.selected = True
        print("Verified", self.model, flush=True)


def verify_model(data, model=MODEL):
    opts = {o["id"]: o["currentValue"] for o in data["configOptions"]}
    require((opts.get("model"), opts.get("thought_level")) == tuple(model.rsplit("-", 1))
            and opts.get("mode") == "default", "model or mode mismatch")


def challenge(run, index, env):
    code = str(100000 + secrets.randbelow(900000))
    color = secrets.choice(COLORS)
    if index == 0:
        canvas = Image.new("RGB", (3300, 2550), "white")
        pen = ImageDraw.Draw(canvas)
        pen.ellipse((850, 475, 2450, 2075), outline=color, width=110)
        pen.line((500, 1275, 2800, 1275), fill="gray", width=3)
        pen.line((1650, 160, 1650, 2390), fill="gray", width=3)
        target = dict(code=code, color=color, action="circle")
    else:
        png = env.render()
        (run / "raw-render.png").write_bytes(png)
        canvas = Image.open(io.BytesIO(png)).convert("RGB")
        pen = ImageDraw.Draw(canvas)
        pen.rectangle((1100, 350, 1360, 610), fill=color)
        target = dict(code=code, color=color, shape="circle")
    w, h = canvas.size
    pen.text((w//2, h//2), code, font=ImageFont.truetype("arialbd.ttf", w//12),
             fill="black", anchor="mm", stroke_width=5, stroke_fill="white")
    path = run / ("drawing.png" if not index else "render.png")
    canvas.save(path)
    write(run / f"key-{index}.json", target)
    return path.read_bytes()


def parse(text):
    text = text.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3].removeprefix("json").strip()
    return json.loads(text, object_pairs_hook=unique)


def exercise(run, ask):
    env = Environment()
    env.start(dict(turns=2, operations=2, batch=1, allowed=["circle", "submit"]))
    try:
        for i, question in enumerate(QUESTIONS):
            png = challenge(run, i, env)
            raw = ask(question, png)
            write(run / f"response-{i}.json", raw)
            answer = parse(raw)
            require(answer == read(run / f"key-{i}.json"), f"visual mismatch on image {i+1}")
            print("Verified", i+1, answer, flush=True)
            if i == 0:
                obs, *_ = env.step(dict(action=answer["action"], center=[10, 10], radius=5))
                require(obs["results"][0]["ok"], "circle creation failed")
        env.step(dict(action="submit"))
        shutil.copyfile(env.path, run / "submission.dxf")
    finally:
        env.close()


def verify(run):
    for i, size in enumerate(((3300, 2550), (2400, 1500))):
        path = run / ("drawing.png" if not i else "render.png")
        with Image.open(path) as img:
            require(img.size == size, "resolution mismatch")
        require(parse(read(run / f"response-{i}.json")) == read(run / f"key-{i}.json"), "incorrect response")
    doc = ezdxf.readfile(run / "submission.dxf")
    entity, = doc.modelspace()
    require(doc.units == 4 and entity.dxftype() == "CIRCLE" and entity.dxf.center == (10, 10, 0)
            and entity.dxf.radius == 5, "invalid saved geometry")


def audit(run):
    verify(run)
    result = read(run / "result.json")
    require(result["model"] == MODEL and result["workspace_empty"], "session mismatch")
    messages = lines(run / "events.jsonl")
    replies = {m["id"]: m["result"] for m in messages if "id" in m}
    require(set(replies) == set(range(1, 7)) and replies[2]["sessionId"] == result["session"],
            "unexpected requests")
    verify_model(replies[4])
    for i, name in enumerate(("drawing.png", "render.png")):
        expected = prompt(result["session"], QUESTIONS[i], (run / name).read_bytes())
        expected["id"] = i+5
        require(read(run / f"request-{i+5}.json") == expected, "attachment mismatch")
    chunks = []
    selected = False
    for msg in messages:
        if msg.get("id") == 4:
            selected = True
        if "method" in msg:
            params = msg["params"]
            require(params["sessionId"] == result["session"], "unexpected session")
            update = params["update"]
            kind = update["sessionUpdate"]
            require(kind not in ("tool_call", "tool_call_update"), "unexpected tool use")
            if kind == "config_option_update" and selected:
                verify_model(update)
            if kind == "agent_message_chunk":
                chunks.append(update["content"]["text"])
        if msg.get("id") in (5, 6):
            i = msg["id"] - 5
            require(msg["result"]["stopReason"] == "end_turn" and
                    "".join(chunks).strip() == read(run / f"response-{i}.json"), "response mismatch")
            chunks.clear()
    return [replies[k]["usage"] for k in (5, 6)]


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--audit":
        print(audit(Path(sys.argv[2])))
        return
    run = Path("runs") / ("acp-smoke-"+uuid4().hex[:12])
    run.mkdir()
    print(run, flush=True)
    with tempfile.TemporaryDirectory(prefix="acp-") as folder:
        work, env, cmd = isolate(Path(folder))
        live = sys.argv[1:] == ["--live"]
        def usage(name):
            data = json.loads(local([cmd[0], "usage", "--json"], work, env))
            write(run / name, data)
            print(name, quota(data), flush=True)
            return min(quota(data).values())

        if live:
            require(usage("before.json") > 0, "quota exhausted")
        proc = subprocess.Popen(cmd, env=env, cwd=work, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, encoding="utf8")
        try:
            client = Client(proc, run)
            data = client.open(work)
            client.select(data)
            if live:
                def ask(text, png):
                    require(client.selected and not list(work.iterdir()), "unsafe session")
                    answer = client.call("session/prompt", prompt(client.session, text, png)["params"])
                    require(not list(work.iterdir()), "workspace changed")
                    return answer
                exercise(run, ask)
                verify(run)
                write(run / "result.json", dict(model=MODEL, session=client.session, workspace_empty=True,
                                               input_verified=True, render_verified=True, reward=1))
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            if live:
                usage("after.json")


if __name__ == "__main__":
    main()
