"""One real CLI call with the player's exact arguments and allowlisted environment; prints the identity fields of the
init, assistant and result messages (never any environment value). A build-time check, not a practice game.

From players/claude:  bash -c '[ -f ~/.sf2-env ] && . ~/.sf2-env; uv run --no-project python dev/probe_identity.py'
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import player  # noqa: E402

env = player.cli_env()
print("env names passed to the CLI:", sorted(env))
cli = player.shutil.which("claude", path=env.get("PATH")) or player.CLI_FALLBACK_PATH
player.CLI_CWD.mkdir(exist_ok=True)
msg = {"type": "user", "message": {"role": "user", "content": [
    {"type": "text", "text": "Identity probe: reply with exactly {\"frames\": [[],[],[],[],[],[],[],[],[],[],[],[]], "
                             "\"say\": \"Probe.\"}"}]}}
p = subprocess.run([cli, *player.CLI_ARGS], cwd=player.CLI_CWD, input=json.dumps(msg) + "\n", env=env,
                   capture_output=True, text=True, timeout=60)
print("rc", p.returncode)
for line in p.stdout.splitlines():
    try:
        o = json.loads(line)
    except ValueError:
        print("non-JSON line:", line[:200])
        continue
    t = o.get("type")
    if t == "system" and o.get("subtype") == "init":
        keep = {k: o.get(k) for k in ("model", "tools", "mcp_servers", "apiKeySource", "permissionMode",
                                      "claude_code_version", "output_style", "agents", "skills", "plugins")}
        print("INIT", json.dumps(keep))
        print("INIT keys", sorted(o))
        print("init_mismatch ->", player.init_mismatch(o))
    elif t == "assistant":
        m = o.get("message") or {}
        print("ASSISTANT model", m.get("model"), "error", o.get("error"), "content types",
              [c.get("type") for c in m.get("content") or []])
    elif t == "result":
        print("RESULT subtype", o.get("subtype"), "is_error", o.get("is_error"), "modelUsage keys",
              list((o.get("modelUsage") or {}).keys()), "result", repr(o.get("result"))[:200])
        print("RESULT keys", sorted(o))
        print("result_mismatch ->", player.result_mismatch(o))
    else:
        print("OTHER", t, o.get("subtype"))
print("stderr:", p.stderr.strip()[:300])
