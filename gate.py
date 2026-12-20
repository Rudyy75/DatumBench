"""PreToolUse policy for the synthetic smoke session only."""
import json
import sys
from pathlib import Path

decision = "deny"
try:
    call = json.load(sys.stdin)["toolCall"]
    name = call["name"]
    args = call.get("args", {})
    with Path(__file__).with_suffix(".jsonl").open("a") as log:
        print(json.dumps(name), file=log)
    if (name == "call_mcp_tool" and args.get("ServerName") == "smoke"
            and args.get("ToolName") in ("drawing", "create_circle", "submit")):
        decision = "allow"
except Exception:
    pass
finally:
    print(json.dumps({"decision": decision}))

