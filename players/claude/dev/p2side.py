"""Dev-only: specials from the P2 seat (facing left) for both pairings."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from movelab import run
D, R, L = "down", "right", "left"
seqs = {"hadouken d,df,f+HP": [[D], [D, L], [L, "HP"]],
        "shoryu f,d,df+HP": [[L], [D], [D, L, "HP"]],
        "tatsu d,db,b+HK": [[D], [D, R], [R, "HK"]]}
for pair in (("ryu", "ken"), ("ken", "ryu")):
    for name, s in seqs.items():
        f0, out = run((), s, total=90, pair=pair)
        print(pair, "P2", name, "p1dmg", f0.p1.health - out[-1].p1.health, "p2 y min", min(f.p2.y for f in out), "p2 x", f0.p2.x, "->", out[-1].p2.x)
    for name, s in {"hadouken": [[D], [D, R], [R, "HP"]], "shoryu": [[R], [D], [D, R, "HP"]], "tatsu": [[D], [D, L], [L, "HK"]]}.items():
        f0, out = run(s, total=90, pair=pair)
        print(pair, "P1", name, "p2dmg", f0.p2.health - out[-1].p2.health, "p1 y min", min(f.p1.y for f in out), "p1 x", f0.p1.x, "->", out[-1].p1.x)
