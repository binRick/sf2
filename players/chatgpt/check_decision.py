"""Validate one real decision against the official starting image and facts."""
import json
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1]))
from referee import protocol
from referee.buttons import validate_reply
from referee.config import load_config
from referee.emulator import Emulator
from referee.facts import accepts_input, read_facts
from referee.menus import start_state_path


def main():
    cfg = load_config()
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        png = Path(temp) / "frame.png"
        emu = Emulator(cfg)
        try:
            emu.load_state(start_state_path(cfg, "ryu", "ken").read_bytes())
            facts = read_facts(emu.ram())
            while not accepts_input(facts.phase):
                emu.step([], [])
                facts = read_facts(emu.ram())
            png.write_bytes(emu.frame_png())
        finally:
            emu.close()
        with subprocess.Popen([str(ROOT / "run")], cwd=ROOT, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as proc:
            try:
                hello = protocol.hello("CHATGPT", "P2", "ken", cfg)
                decision = protocol.decide(17, "validation", 1, 1, 1, "P2", "ken", png, facts)
                started = time.monotonic()
                for msg in (hello, decision):
                    proc.stdin.write(json.dumps(msg) + "\n")
                proc.stdin.flush()
                with selectors.DefaultSelector() as selector:
                    selector.register(proc.stdout, selectors.EVENT_READ)
                    if not selector.select(cfg.answer_timeout_s):
                        raise SystemExit("Validation exceeded the referee's 20-second deadline")
                line = proc.stdout.readline()
                elapsed = time.monotonic() - started
                if not line:
                    raise SystemExit("Player closed stdout")
                reply = json.loads(line)
                print(f"Wall seconds {elapsed:.3f}\nReply {line}", end="")
                _, error = validate_reply(reply, 17)
                if error:
                    raise SystemExit(f"Validation failed: {error}")
            finally:
                if proc.poll() is None:
                    proc.stdin.write('{"type":"bye"}\n')
                    proc.stdin.flush()
                proc.wait(timeout=3)
            if proc.stdout.read() or proc.returncode:
                raise SystemExit("Unexpected lifecycle output or exit status")


if __name__ == "__main__":
    main()
