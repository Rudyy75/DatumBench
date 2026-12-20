"""One isolated synthetic agy attempt. No retries or benchmark inputs."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

MODEL = "gemini-4-hydrogen-low"
PROMPT = ("Only use the three smoke MCP tools, once each in order. Call drawing. "
          "Read the square fill color from the image and pass it as square_color to create_circle. "
          "Read the circle fill from the new image and pass it as circle_color to submit. "
          "Use lowercase red, blue, green or yellow. If an image is unavailable stop without guessing. "
          "After submission report both colors. No other actions.")


def main():
    if not __debug__:
        raise RuntimeError("Isolation checks require assertions enabled")
    root = Path(tempfile.mkdtemp(prefix="datum-"))
    work = root / "empty"
    work.mkdir()
    profile = root / "profile"
    config = profile / ".gemini/config"
    config.mkdir(parents=True)
    run = Path("runs").resolve() / root.name
    run.mkdir(parents=True)
    print(run, flush=True)
    env = {k: os.environ[k] for k in ("SystemRoot", "PATH", "COMSPEC", "PATHEXT", "TEMP", "TMP")}
    env.update(dict.fromkeys(("USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"), str(profile)))
    python = sys.executable
    gate = shutil.copy("gate.py", root)
    server = shutil.copy("smoke.py", root)
    hook = subprocess.list2cmdline([python, "-I", gate])
    (config / "hooks.json").write_text(json.dumps({"limit": {"PreToolUse": [
        {"matcher": ".*", "hooks": [{"type": "command", "command": hook}]}]}}))
    (config / "mcp_config.json").write_text(json.dumps({"mcpServers": {"smoke": {
        "command": python, "args": ["-I", server, str(run)], "eager": True}}}))
    for name, server_name, tool, expected in [
            ("view_file", "", "", "deny"), ("run_command", "", "", "deny"),
            ("search_web", "", "", "deny"), ("call_mcp_tool", "other", "drawing", "deny"),
            ("call_mcp_tool", "smoke", "read", "deny"), ("call_mcp_tool", "smoke", "drawing", "allow")]:
        call = dict(name=name, args=dict(ServerName=server_name, ToolName=tool))
        result = subprocess.check_output([python, "-I", gate], cwd=work, env=env,
                                         input=json.dumps({"toolCall": call}), text=True)
        assert json.loads(result)["decision"] == expected
    (root / "gate.jsonl").rename(root / "preflight.jsonl")
    permissions = dict(allow=["mcp(smoke/*)"], deny=[x+"(*)" for x in
                       ("read_file", "write_file", "command", "read_url", "execute_url", "download_url")])
    settings = dict(permissions=permissions, allowNonWorkspaceAccess=False)
    agy = [shutil.which("agy"), "--no-server", "--settings", json.dumps(settings), "--model", MODEL]

    def execute(label, args, timeout=60):
        path = run / label
        with path.open("xb") as out, (run / (label+".err")).open("xb") as err:
            subprocess.run(args, env=env, cwd=work, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                           check=True, timeout=timeout)
        return path.read_text(encoding="utf8")

    print(execute("version", [agy[0], "--version"]))
    report = json.loads(execute("permissions.json", agy+["-p", "/permissions", "--output-format", "json"]))
    rules = report["command"]["data"]["permissions"]
    assert [r for r in rules if len(r)>1] == [dict(scope="global", **permissions)]
    servers = execute("servers", [agy[0], "mcp", "list"])
    print(servers)
    assert len(servers.strip().splitlines()) == 2
    assert servers.splitlines()[1].split()[:3] == ["smoke", "stdio", "enabled"]
    assert not list(work.iterdir())
    quota = json.loads(execute("before.json", [agy[0], "usage", "--json"]))
    assert quota["status"] == "SUCCESS" and "Limit Remaining" in quota["response"]
    print(quota["response"], flush=True)
    if sys.argv[1:] != ["--live"]:
        return
    (run / "prompt.txt").write_text(PROMPT)
    try:
        execute("events.jsonl", agy+["--disable-slash-commands", "--print-timeout", "360s",
                "--output-format", "stream-json", "-p", PROMPT], 380)
    finally:
        if (root / "gate.jsonl").exists():
            shutil.copy(root / "gate.jsonl", run)
        execute("after.json", [agy[0], "usage", "--json"])
    assert not list(work.iterdir())
    from verify_smoke import verify
    print(verify(run))


if __name__ == "__main__":
    main()


