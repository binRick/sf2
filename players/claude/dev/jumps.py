"""Dev-only: jump arcs, jump-in attack timing, throws (P1 vs idle P2)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from movelab import run, walk
# Jump arc: forward jump from start
f0, out = run([["up", "right"]] * 3, total=60)
print("forward jump: frame:y,x ->", [(i, f.p1.y, f.p1.x) for i, f in enumerate(out) if i % 4 == 0 or f.p1.y == 192][:20])
f0, out = run([["up"]] * 3, total=60)
land = next(i for i, f in enumerate(out) if i > 5 and f.p1.y == 192)
print("neutral jump lands at frame", land)
for k in (0, 6, 12, 20):
    res = []
    for t in range(8, 40, 3):
        f0, out = run([["up", "right"]] * 3 + [[]] * (t - 3) + [["HK"]], total=80, pre=walk("left", k) if k else None)
        dmg = f0.p2.health - out[-1].p2.health
        res.append(f"t{t}:{dmg}")
    print(f"jump HK start dx={f0.p2.x - f0.p1.x}:", " ".join(res))
for k in (36, 40, 44):
    for b in ("HP", "MP", "HK"):
        f0, out = run([["right", b]], total=60, pre=walk("right", k))
        print(f"throw? right+{b} dx={f0.p2.x - f0.p1.x} p2dmg={f0.p2.health - out[-1].p2.health} p1x {f0.p1.x}->{out[-1].p1.x} p2x {f0.p2.x}->{out[-1].p2.x}")
# walking speeds
f0, out = run([["right"]] * 24, total=24); print("walk fwd 24f:", out[-1].p1.x - f0.p1.x)
f0, out = run([["left"]] * 24, total=24); print("walk back 24f:", out[-1].p1.x - f0.p1.x)
