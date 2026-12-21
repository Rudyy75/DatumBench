"""Local scripted MCP client testing only. No model launcher or provider credentials."""
import base64
import json
from pathlib import Path
import sys

TOOLS = [
    dict(name="drawing", description="Get the task and drawing once before editing.",
         inputSchema=dict(type="object", properties={}, additionalProperties=False)),
    dict(name="cad", description="Execute an ordered batch. Use render for PNG feedback and submit to finish.",
         inputSchema=dict(type="object", properties={"actions": dict(type="array", minItems=1,
                          items=dict(type="object", required=["action"],
                                     properties={"action": dict(type="string")}))},
                          required=["actions"], additionalProperties=False)),
]


def unique(fields):
    obj = dict(fields)
    if len(fields) != len(obj):
        raise ValueError("Duplicate field")
    return obj


def send(key, result):
    print(json.dumps(dict(jsonrpc="2.0", id=key, result=result)), flush=True)


def image(data):
    return dict(type="image", mimeType="image/png", data=base64.b64encode(data).decode())


def feedback(key, obs, status):
    blocks = []
    results = []
    for item in obs["results"]:
        entry = item.copy()
        if "image" in entry:
            blocks.append(image(entry.pop("image")))
            entry["image_index"] = len(blocks)
        results.append(entry)
    text = json.dumps(dict(results=results, turns_remaining=obs["turns_remaining"], status=status))
    send(key, dict(content=[dict(type="text", text=text), *blocks]))


def serve(task, run, plate=False, public_only=False):
    from environment import Environment
    if not public_only:
        from episode import COUNTERS, events, record
    pending = None
    delivered = False

    def agent(obs):
        nonlocal pending, delivered
        if pending is not None:
            feedback(pending, obs, "active")
            pending = None
        for line in sys.stdin:
            try:
                request = json.loads(line, object_pairs_hook=unique, parse_constant=reject_constant)
            except ValueError:
                error(None, -32700)
                continue
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                error(None, -32600)
                continue
            if "id" not in request:
                continue
            key = request["id"]
            method = request.get("method")
            params = request.get("params", {})
            if type(key) not in (str, int) or not isinstance(params, dict):
                error(None, -32600)
            elif method == "initialize":
                send(key, dict(protocolVersion="2025-06-18", capabilities={"tools": {}},
                               serverInfo=dict(name="datumbench", version="1")))
            elif method == "tools/list":
                send(key, dict(tools=TOOLS))
            elif method == "ping":
                send(key, {})
            elif method == "tools/call":
                name = params.get("name")
                args = params.get("arguments", {})
                if public_only:
                    with (run / "calls.jsonl").open("a", encoding="utf8") as log:
                        print(json.dumps(request), file=log)
                if name == "drawing" and args == {} and not delivered:
                    public = {k: v for k, v in obs.items() if k != "drawing"}
                    send(key, dict(content=[dict(type="text", text=json.dumps(public)), image(obs["drawing"])]))
                    delivered = True
                elif (name == "cad" and delivered and isinstance(args, dict)
                      and args.keys() == {"actions"} and isinstance(args["actions"], list)):
                    pending = key
                    if public_only:
                        return args["actions"]
                    return dict(model="scripted", conversation_id=run.name, usage=dict.fromkeys(COUNTERS, 0),
                                action=args["actions"])
                else:
                    error(key, -32602)
            else:
                error(key, -32601)
        raise ConnectionError("Client disconnected")

    if public_only:
        from shutil import copyfile
        env = Environment()
        public = json.loads((task / "public.json").read_text(encoding="utf8"))
        public["drawing"] = (task / "drawing.png").read_bytes()
        if (run / "calls.jsonl").exists():
            raise RuntimeError("Session already started")
        try:
            obs = env.start(public)
            while True:
                actions = agent(obs)
                obs, _, done, truncated, _ = env.step(actions)
                if env.path.exists():
                    copyfile(env.path, run / ("submission.dxf" if done else "saved.dxf"))
                for i, item in enumerate(obs["results"]):
                    if "image" in item:
                        (run / f"render-{len(env.history)}-{i}.png").write_bytes(item["image"])
                with (run / "outputs.jsonl").open("a", encoding="utf8") as log:
                    print(json.dumps(obs, default=lambda b: image(b)), file=log)
                if done or truncated:
                    feedback(pending, obs, "submitted" if done else "truncated")
                    pending = None
                    break
        except ConnectionError:
            return
        finally:
            env.close()
        for line in sys.stdin:
            request = json.loads(line)
            if "id" in request:
                error(request["id"], -32600)
        return
    result = record(task, run, agent, plate=plate)
    if pending is not None and result["status"] in ("submitted", "truncated"):
        last = events(run)[-1]
        for item in last["results"]:
            if "screenshot" in item:
                item["image"] = (run / item.pop("screenshot")).read_bytes()
        feedback(pending, last, result["status"])


def reject_constant(value):
    raise ValueError(value)


def error(key, code):
    print(json.dumps(dict(jsonrpc="2.0", id=key, error=dict(code=code, message="Invalid request"))), flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--plate", action="store_true")
    args = parser.parse_args()
    serve(args.task, args.run, args.plate)
