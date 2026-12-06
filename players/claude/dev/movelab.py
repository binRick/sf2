"""Dev-only move lab (never used during a game): replays scripted P1/P2 button frames from the official start
state in the emulator and reports facts, to verify input timings for the fixed prompt's move notes.

uv run python players/claude/dev/movelab.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from referee.config import load_config  # noqa: E402
from referee.emulator import Emulator  # noqa: E402
from referee.facts import Phase, read_facts  # noqa: E402
from referee.menus import start_state_path  # noqa: E402

cfg = load_config()
emu = Emulator(cfg)


def fight_state(p1="ryu", p2="ken") -> bytes:
    emu.load_state(start_state_path(cfg, p1, p2).read_bytes())
    while read_facts(emu.ram()).phase != Phase.FIGHTING:
        emu.step((), ())
    return emu.save_state()


START = {("ryu", "ken"): fight_state("ryu", "ken"), ("ken", "ryu"): fight_state("ken", "ryu")}


def facts():
    f = read_facts(emu.ram())
    return f


def run(p1_frames, p2_frames=(), total=None, pair=("ryu", "ken"), pre=None, shots=None, quiet=False):
    """pre: list of (p1, p2) frames to run first (e.g. walking). Returns per-frame facts after the move."""
    emu.load_state(START[pair])
    for a, b in pre or []:
        emu.step(a, b)
    f0 = facts()
    total = total or max(len(p1_frames), len(p2_frames))
    out = []
    for i in range(total):
        a = p1_frames[i] if i < len(p1_frames) else ()
        b = p2_frames[i] if i < len(p2_frames) else ()
        emu.step(a, b)
        f = facts()
        out.append(f)
        if shots and i in shots:
            Path(shots[i]).write_bytes(emu.frame_png())
    return f0, out


def summary(name, f0, out):
    hit_at = next((i for i, f in enumerate(out) if f.p2.health < f0.p2.health), None)
    selfhit = next((i for i, f in enumerate(out) if f.p1.health < f0.p1.health), None)
    miny = min((f.p1.y for f in out if f.p1.y is not None), default=None)
    print(f"{name:40s} dx0={f0.p2.x - f0.p1.x:4d} p2dmg={f0.p2.health - out[-1].p2.health:3d} hit@{hit_at} "
          f"p1dmg={f0.p1.health - out[-1].p1.health:3d} selfhit@{selfhit} p1 y min={miny} p1 x {f0.p1.x}->{out[-1].p1.x}")


def walk(direction, n):
    return [((direction,), ())] * n


if __name__ == "__main__":
    D, R, L, U = "down", "right", "left", "up"
    tests = {
        "hadouken d,d,df,df,f,f+LP": [[D], [D], [D, R], [D, R], [R], [R, "LP"]],
        "hadouken d,df,f+LP (1 each)": [[D], [D, R], [R, "LP"]],
        "hadouken d,df,f,f+HP": [[D], [D, R], [R], [R, "HP"]],
        "hadouken d,d,df,df,f,f,f+HP x3": [[D], [D], [D, R], [D, R], [R], [R, "HP"], [R, "HP"], [R, "HP"]],
        "shoryu f,d,df+LP": [[R], [D], [D, R, "LP"]],
        "shoryu f,f,d,d,df,df+HP": [[R], [R], [D], [D], [D, R], [D, R, "HP"]],
        "shoryu f,n,d,df+HP": [[R], [], [D], [D, R, "HP"]],
        "tatsu d,d,db,db,b,b+HK": [[D], [D], [D, L], [D, L], [L], [L, "HK"]],
        "tatsu d,db,b+LK": [[D], [D, L], [L, "LK"]],
    }
    for name, seq in tests.items():
        f0, out = run(seq, total=90)
        summary(name, f0, out)
    # Same specials at close range (walk in first).
    for name in ("shoryu f,f,d,d,df,df+HP", "tatsu d,d,db,db,b,b+HK"):
        f0, out = run(tests[name], total=90, pre=walk(R, 40))
        summary("close " + name, f0, out)
