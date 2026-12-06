"""Dev probe: time one claude -p call with an image sent via stream-json stdin, tools disabled."""
import base64, io, json, subprocess, sys, time
from PIL import Image
img = Image.open(sys.argv[1]).convert("RGB").resize((512, 448), Image.NEAREST)
buf = io.BytesIO(); img.save(buf, "PNG")
msg = {"type": "user", "message": {"role": "user", "content": [
    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}},
    {"type": "text", "text": "Describe the two fighters' positions in one sentence, then reply with JSON {\"ok\":true}."}]}}
cmd = ["claude", "-p", "--model", "claude-opus-5-5", "--effort", "low", "--tools", "",
       "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
       "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "",
       "--disable-slash-commands", "--system-prompt", "You are a terse assistant."] + sys.argv[2:]
t = time.monotonic()
p = subprocess.run(cmd, input=json.dumps(msg) + "\n", capture_output=True, text=True)
dt = time.monotonic() - t
for line in p.stdout.splitlines():
    try: o = json.loads(line)
    except Exception: print("RAW", line[:300]); continue
    if o.get("type") in ("system",): print("SYSTEM", {k: o.get(k) for k in ("subtype","model","tools","permissionMode")})
    elif o.get("type") == "result": print("RESULT", json.dumps(o)[:1500])
    elif o.get("type") == "assistant": print("ASSIST", json.dumps(o["message"].get("content"))[:500])
print("rc", p.returncode, "stderr", p.stderr[:500]); print("seconds", round(dt, 2))
