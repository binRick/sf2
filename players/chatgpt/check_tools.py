"""Offline transport test: inspect CLI request metadata, never send it upstream."""
import json
from pathlib import Path
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from route import ROOT, command, environment


class Sink(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.observed = payload
        self.send_error(400, "offline audit complete")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT) as temp, HTTPServer(("127.0.0.1", 0), Sink) as sink:
        png = Path(temp) / "fixture.png"
        from PIL import Image
        Image.new("RGB", (32, 32)).save(png)
        threading.Thread(target=sink.serve_forever, daemon=True).start()
        args = command() + ["-c", 'model_provider="offline"',
                            "-c", 'model_providers.offline.name="Offline request inspection"',
                            "-c", f'model_providers.offline.base_url="http://127.0.0.1:{sink.server_port}/v1"',
                            "-c", 'model_providers.offline.wire_api="responses"',
                            "-c", 'model_providers.offline.requires_openai_auth=false',
                            "--strict-config", "--image", str(png),
                            "--output-schema", str(ROOT / "reply.schema.json"), "-"]
        p = subprocess.run(args, input="Transport test.", text=True, capture_output=True,
                           cwd=ROOT, env=environment(), timeout=30)
        if not hasattr(sink, "observed"):
            raise RuntimeError(p.stderr + p.stdout)
        payload = sink.observed
        model, reasoning, tools = payload["model"], payload["reasoning"], payload.get("tools", [])
        print(model, reasoning, "tools", [t.get("name", t["type"]) for t in tools])
        assert model == "gpt-6.2-astra" and reasoning["effort"] == "low" and not tools
        content = [c for item in payload["input"] if isinstance(item.get("content"), list)
                   for c in item["content"]]
        assert any("Transport test." in c.get("text", "") for c in content)
        assert any(c.get("type") == "input_image" and
                   c["image_url"].startswith("data:image/") for c in content)
