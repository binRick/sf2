"""Summarise one of MY OWN practice tapes: decisions, result, per-side latency and invalid/late counts.

uv run --no-project python players/claude/dev/stats.py tapes/prac01/practice-1 [more game dirs...]
"""
import json
import statistics
import sys
from pathlib import Path

for d in map(Path, sys.argv[1:]):
    recs = [json.loads(l) for l in (d / "records.jsonl").read_text().splitlines() if l.strip()]
    meta = json.loads((d / "meta.json").read_text())
    res = json.loads((d / "result.json").read_text()) if (d / "result.json").exists() else {}
    decs = [r for r in recs if r["type"] == "decision"]
    print(f"== {d}")
    print(f"   result: {res.get('status')} winner={res.get('winner')} rounds={res.get('rounds')} decisions={len(decs)}")
    for side in ("P1", "P2"):
        secs = [r["answers"][side]["seconds"] for r in decs if r["answers"][side]["status"] == "ok"]
        counts = {}
        for r in decs:
            s = r["answers"][side]["status"]
            counts[s] = counts.get(s, 0) + 1
        who = (meta.get("seats", {}).get(side) or {}).get("spec")
        med = statistics.median(secs) if secs else None
        mx = max(secs) if secs else None
        print(f"   {side} {who or ''}: statuses={counts} median={med and round(med, 2)}s max={mx and round(mx, 2)}s")
    if decs:
        last = decs[-1]["facts"]
        print(f"   last facts: timer {last['timer']} p1 hp {last['p1']['health']} p2 hp {last['p2']['health']}")
