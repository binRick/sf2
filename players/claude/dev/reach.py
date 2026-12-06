"""Dev-only: reach of Ryu normals by distance (P1 Ryu vs idle P2 Ken)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from movelab import run, walk
btns = ["LP", "MP", "HP", "LK", "MK", "HK"]
print("dx  " + " ".join(f"{b:>4}" for b in btns) + " | " + " ".join(f"c{b:>4}" for b in btns))
for k in range(0, 45, 4):
    row, crow, dx0 = [], [], None
    for b in btns:
        for crouch, acc in ((False, row), (True, crow)):
            seq = [["down", b] if crouch else [b]] + ([["down"]] * 3 if crouch else [])
            f0, out = run(seq, total=40, pre=walk("right", k))
            dx0 = f0.p2.x - f0.p1.x
            dmg = f0.p2.health - out[-1].p2.health
            acc.append(f"{dmg:4d}")
    print(f"{dx0:3d} " + " ".join(row) + " | " + " ".join(crow))
