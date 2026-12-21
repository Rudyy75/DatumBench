"""Allow only the designated MCP server and its explicit operations."""
import json
import sys
from pathlib import Path

decision = "deny"
try:
    call = json.load(sys.stdin)["toolCall"]
    name = call["name"]
    args = call.get("args", {})
    pilot = sys.argv[1:] == ["pilot"]
    server = "datum" if pilot else "smoke"
    allowed = ("drawing", "cad") if pilot else ("drawing", "create_circle", "submit")
    valid = (name == "call_mcp_tool" and args.get("ServerName") == server
             and args.get("ToolName") in allowed)
    with Path(__file__).with_suffix(".jsonl").open("a") as log:
        print(json.dumps((args["ToolName"] if valid else "denied") if pilot else name), file=log)
    if valid:
        decision = "allow"
except Exception:
    pass
finally:
    print(json.dumps({"decision": decision}))

