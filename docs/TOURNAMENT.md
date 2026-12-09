# SF2 multi-model league

Eight local models enter a separate facts-only league. The earlier screenshot-based
Sol/Astra exhibition and paused Claude finals retain their original records.
No Codex calls are made by the new players, scheduler, verifier, or renderer.

Field: Qwen3 4B, Qwen 2.5 3B, Llama 3.2 3B, Gemma3 4B, Phi4 Mini,
Granite 3.3 2B, Mistral 7B, and Gemma2 2B. These are intended entrants;
installed model digests and genuine paired preflights must confirm eligibility.
Downloads and preflight failures are not tournament losses.

Registration v4 replaces DeepSeek R1 with Gemma2 before any official game.
DeepSeek exhausted the common token cap without a control answer; the SmolLM2
reserve returned malformed JSON. Gemma2 passed a diagnostic referee validation.
The v3 freeze, fixtures, profiles and evidence remain under `protocol-v3/`.
Every v4 entrant must pass fresh paired qualification on Ollama 0.40.16.
The common prompt, controls, token cap and one-minute deadline are unchanged.

Every model receives identical selected RAM facts, the common prompt, its own last
two decisions, and a sixty-second answer deadline. No screenshot or tools go to
these models. Every decision chooses six direction codes and attack-button sets, each lasting two frames. The schema
permits only legal directional combinations, and the same mechanical mapping is
used for every model.
The adapter only expands those sets into twelve frames. It never repairs invalid
plans or supplies a strategy fallback. Invalid answers follow the existing
referee's published rules and are retained in the tape.

Seven circle rounds contain four pairings each. Each pairing plays two games,
swapping models between Ryu/P1 and Ken/P2: **56 league games**, fourteen per model.
Each game is first to two rounds. Standings use game wins plus half a point for a
draw, then round difference, then the predeclared model ID for seeding only.
Tied standings are reported as such; ID order is not evidence of model strength.
The top four enter first-to-two-game semifinals (1 vs 4, 2 vs 3) and a final.
The first two games swap seats. Subsequent seat assignments use a deterministic
SHA-256 draw of the tournament ID and series name, declared in the scheduler.
A series with no winner after five games stops for review rather than inventing
an outcome. No generalized intelligence ranking follows from these matches.

## Runtime

- Controller/status: `renders/tournament-20261206/STATUS.json`.
- Frozen referee, protocol, model IDs and native player hashes: `FREEZE.json`.
- Model endpoint: loopback port 11438 on the controller; no SSH forward.
- SSD: `/Volumes/SharedSSD/projects/sf2/tournament-20261206` on the rendering host;
  same path over authenticated SMB on the controller.
- Volume UUID: `C655A2F6-DC3D-41CE-B259-CD107B54BCA2`.
- Dedicated model store and service are separate from the shared model migration.
- Native adapters run under sf2claude and sf2chatgpt in separate tournament paths.
  No original finals player, prompt, login profile or session history is reused.

After downloads, run `scripts/tournament.py preflight`, then `run` using the
repository Python environment. A worker lock prevents duplicate recording. A
missing SSD mount fails closed. Completed game tapes and verified exports are
retained on restart; an unfinished game requires explicit reviewed resume.
Render temporary files also go on SSD. Existing internal files are not migrated
or deleted by this setup. Model hashes are captured during preflight.

## Stories and videos

Each completed game is replayed frame by frame against its hashes. The story
extractor captures round-ending health, observed health deficits, decision
validity and latency, tied to exact replay frame numbers. Candidate stories need
visual confirmation; model speech is evidence of intent, not proof of tactics.
Look for close finishes, comebacks, rematch reversals, matchup differences and
plans that visibly fail. Retain counterexamples and distinguish anecdotes from
consistent findings across swapped games.

Use the approved saved MK announcer and arena 35 effect. Keep narration sparse:
open with a short hook, let the game music and effects carry the exchange, then
explain the recorded payoff. Preserve audible stretches of un-ducked game audio
between lines, following HKWML2qHLPM. End every new narrated cut with the required
spoken line, "like and subscribe for more". Review speech, mix edges, tails,
frame timing, continuous picture coverage and the encoded preview before upload.

Audience-facing narration, captions, titles, descriptions and thumbnails must not
mention Mac or mini. Infrastructure details remain in internal production notes.
No winner narration is written before its result is recorded and replay-verified.

### Preflight resource correction

Initial paired practice found a GPU out-of-memory failure while other jobs held
most inference memory on the rendering host. No official game had begun. The
inference service now runs on the controller's larger memory pool, using a bounded working cache copied from the dedicated SSD model store; the
remote service continues downloads.
The endpoint remains loopback 11438, without an SSH forward. Models are preloaded
by their assigned SF2 accounts before timed decisions, with no game observation
or generated strategy in the load request. All entrants receive the same final
setup and a fresh full-field preflight. Engine version and installed digests are
recorded. Slow initial weight loading is not counted as a model's decision time.

Qualification can run pair by pair while later entrants finish downloading.
Each missing pair waits only while the downloader PID is confirmed live. All
eight still must pass before any league game begins. This overlaps cold model
loading with downloads without changing the roster, inputs or decision deadline.

### Bounded working model cache

Direct memory-mapped reads from SMB proved slow during a cold load. The canonical
model store remains on SSD. `tournament_cache.py` copies only the current pair's
blobs and manifests to ignored `renders/tournament-20261206/model-cache/`, hashes
every blob against its SHA-256 name, and verifies manifest bytes. The cache caps
pair content at twelve GiB and refuses copies that would leave under three GiB
free. Between pairs it unloads only the dedicated service's models before evicting
its own unneeded cached files. SSD originals are never removed. These copies and
loads happen before the common timed decision window. Installed provenance uses
the canonical manifest-file SHA-256; newer upstream manifest digests can differ
and are retained separately by inventory. All eight entrants use the same cache
and inference engine policy. This is a working copy, not a relocation or backup.

`scripts/tournament_editorial.py` indexes only completed, replay-verified exports.
It proposes round comebacks, low-health finishes, paired sweeps and splits,
repeated seat wins, and faster-responder losses when both players' decisions were
valid throughout that game. It does not call a drawn round a loss, infer motives,
attribute seat effects to a character, award a champion, or publish automatically.
Run it after new export receipts appear; its output is editorial evidence for
review, not a finished script or a new model ranking.

Voice work is serialized against timed player inference. The production helper
waits for a safe cache-copy or replay-export interval, records an operational
hold in `voice/gpu-hold.json`, temporarily holds the tournament supervisor, then
releases it after generation/checks finish or raise an ordinary error. This is
outside timed player decisions. If an operator forcibly stops that helper,
inspect both actual process handles and the hold record before resuming anything;
a PID or status file alone is not proof a process is still the same live job.

### Cooperative GPU access

SF2 qualification and match recording acquire the controller-local
`/Users/Shared/local-inference.lock` before loading models or starting player clocks.
They unload only the dedicated SF2 endpoint's models before releasing it. Other
operators can wrap host TTS/ASR commands with:

```sh
python3 ~/yt-operator/gpu-lease.py -- uv run voice_script.py
```

The canonical helper is `scripts/gpu_lease.py`. It passes arguments directly,
forwards termination signals, and preserves the command's exit status. All jobs
sharing a GPU must cooperate; the lock does not stop unwrapped commands. Acquire
on the actual inference host. Work on mini uses a separate mini-local lease at
`/Volumes/SharedSSD/tournaments/local-inference.lock`, acquired on mini rather
than through the SMB mount. Referee and player protocol rules are unchanged.

Qualification receipts also bind each successful answer to the frozen field's
bytes, inference-engine version, and installed model-manifest digest. Receipts
from another field or engine, missing provenance, duplicate entrants, and changed
weights cannot unlock recordings. An engine experiment therefore requires fresh
qualification before official games.

### Memory headroom (2026-12-09)

An overnight league game ended in a kernel watchdog panic. Each llama-server's
host prompt cache grew to about 8 GiB, filling swap. Start the dedicated service
with `LLAMA_ARG_CACHE_RAM=1024` (prompt reuse only; outputs and the engine
version are unchanged). The worker waits for 35% free memory before each game,
and pauses between games while `renders/tournament-20261206/HOLD` exists so
narration never overlaps timed play. An interrupted game resumes only when
`SF2_RESUME_APPROVED` names its fixture.
