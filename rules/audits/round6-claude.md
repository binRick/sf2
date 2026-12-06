I'm signing off the source of `8a8122655cda6cc30ea19c2d9fa737b69845f076`. Both round‑five blockers from ChatGPT are fixed, every earlier blocker still holds, and I found no new blocker.

All of this comes from reading the code. I only had file read and search tools, so I ran no tests, built nothing and did not check the hashes in `REVIEW.json`. The 354, 361 and 370 full‑suite passes and the 142 focused checks are your reported results; there is no full‑suite result for this commit yet.

I read `CHANGE.diff`, `RESOLUTION.md`, the round‑five reports from both sides, the changed functions in `game.py`, the related code in `player.py`, the regressions in `test_decision_close.py`, and RULES §3 and §6. For the unchanged modules I relied on the earlier rounds (round two included). I changed no files and looked at nothing outside this snapshot.

## Round‑five blockers (ChatGPT) rechecked

| Case | Status | Evidence |
|---|---|---|
| **R5‑1: an explicit down signal lost during the void pause** | **Fixed** | Each pass of the pause loop now takes a fixed `pause_cutoff` while the asks are still running (`game.py:364`). It then calls `_settle` for every side that has no answer yet (`:365-369`), before syncing, counting downs (`:370-374`) and cancelling (`:393-396`). `_settle` waits for the reader to finish any chunk stamped by the cutoff (`:433`, `player.py:506-521`). If the first eligible line arrived by then, it waits for the ask itself (`:435-436`), so an `auth`/`usage_limit`/`unavailable` reply still being classified is judged instead of cancelled. If the deadline has passed, the deadline branch (`:428-431`) settles the answer under the existing rules. The new test (`test_decision_close.py:449-476`, both seats) holds the opponent's classification for more than 0.45 s, past the 0.3 s grace (`REASON_SETTLE_S`, `player.py:45`). On `40a434f` the second pass would have found no task done and cancelled it, so the test's `not task.done()` check would fail. It now names `P1,P2` with `error=='auth'`. |
| **R5‑2: a frame‑cap pause naming a down seat without `at_decision`** (my R5 N2) | **Fixed** | `_pause` now sets `at_decision=self.d` whenever the down set isn't empty (`game.py:519-520`). Resume (`:208-218`) therefore resets exactly the named seats after that decision. A stuck pause naming no one still has no `at_decision`, and `test_game.py:319` keeps checking that. The snapshot test now checks `at_decision` (`test_decision_close.py:445`). |

**Can the new settlement hang?** No. I checked every path:
- **A side already down from EOF or exit:** its `_pending` was cleared by the `finally` in `ask` (`player.py:487`). `_reader_caught_up(…, None)` returns as soon as `_reading_since` is `None`, and `reply_received_by` returns `False`.
- **A side whose deadline has passed:** its ask is either in the timeout catch‑up or in `down_reason`, which is capped at 0.3 s.
- **A side with a reply received by the cutoff:** at worst its ask is blocked in `_write`, and that is capped by its deadline.
- **Seat order:** the cutoff is fixed before either side is settled, so P1 and P2 are judged against the same moment.
- **Whether the decision is void:** this was already decided at `:347-359`. The new code can only add named seats and their reasons.

## Round‑four blockers rechecked on this code

- **EOF recorded before the descriptor is closed: holds.** The empty read posts EOF inside the loop (`player.py:643-646`), before the `finally` closes the descriptor (`:675-678`). `_post` stamps and queues it in one step under the lock (`:714-718`). Test: `:369-419`.
- **A timely first reply survives settlement crossing the deadline, without counting event‑loop turns: holds.** The first `_settle` (`game.py:349-351`) waits for the actual first eligible reply (`:433-436`). The timeout path judges a line by when it was received (`player.py:476-480`, `:501`). Test: `:307-346`.
- **A second disconnect or explicit down during the diagnostic wait resets that seat: holds and is improved.** The loop repeats until no new side appears (`game.py:374-383`). Tests: `:349-366` (EOF and signal) and `:449-476` (signal held in classification). `_down` passes `at_decision` (`:502`), and resume resets every named seat.

## Earlier blockers: unchanged and still holding

- **Earliest observation:** `_mark_down` keeps the earliest time and its cause (`player.py:391-395`). Test: `:269-304`.
- **Long reader:** catch‑up still has no wall‑clock cutoff (`:506-521`). The 5.1 s test still applies (`:170-199`).
- **Retained frames plus a tenth failure:** `_decide` still rescans with `_lost()` (`game.py:322-326`, `:479-493`). The 12‑frame resume test (`:202-266`) is unchanged.
- **Resume:** the reconstruction (`:207-233`) is unchanged; the only new input is `at_decision` on stuck pauses.

## New findings (none blocking)

**L1 — Low: explicit signals have a slightly earlier cut‑off than EOFs** (`game.py:364`, `:372`, `:511`)
- **What happens:** an explicit down is only certain to be named if it arrives by the last `pause_cutoff`. One that arrives after that cutoff but before `_pause` records `observed_at` is named only if its task happened to finish before line `:372`; otherwise its ask is cancelled. An EOF in the same gap is always named.
- **Size and fairness:** the gap is a few milliseconds and treats both seats the same.
- **Rules:** RULES.md:281-283 only promises stdout closures up to `observed_at`, so the code doesn't contradict it, but the rules are silent about signals.
- **Fix:** pass the final `pause_cutoff` into `_pause` and record it, or add one sentence to §6 saying when explicit signals are cut off.

**L2 — Low, carried over (my R5 N1): an exit first seen at the pause is stamped after the pause**
- **What happens:** `_pause` still takes `observed_at` before it calls `sync()` (`game.py:511-514`, `player.py:377-378`). An exit that only `sync()` notices is stamped later and left out of the pause.
- **When:** only if a child process keeps stdout open.
- **Fix:** sync once before taking `observed_at`.

**L3 — Low, test gaps**
- The new signal test stops at `_ask_both`. Neither it nor the stuck‑pause test goes on to rebuild the streaks from the tape on resume, as ChatGPT asked. Reading the code, both would pass.
- My R5 N3 is still open: no test holds the opponent's *first* reply in classification past a short `answer_timeout_s`. Reading the code, that case also passes.

**Still open from earlier rounds (Low):**
- **Training copies:** a reason with a `(first observed: …)` suffix is still blanked in training copies (`tape.py:150-153`). That hides too much rather than too little, and affects both seats equally.
- **Live clock:** the live fight clock still restarts on resume. It affects only the broadcast display.
- **Prompts in `ps`:** check this when reviewing the players.

## SF2 adaptation and fairness

The diff changes only `game.py` (adjudication code that treats both seats the same), the tests and the audit records. The earlier SF2 conclusions stand:
- European v1.0 PAL, three‑star Turbo, equal handicaps, P1 Ryu and P2 Ken.
- LP/MP/HP/LK/MK/HK map to bits 1/9/10/0/8/11, with exact per‑button damage tested on the ROM.
- Health 0 stays playable and 255 is the KO marker.
- Scoring uses round counts, so credits on the same frame don't favour P1, and bouts can end with no winner.
- Both seats get the same frozen facts and screenshot; entrants swap between sets.
- Live screen and replay timing use the core's PAL frame rate.
- Accounts are limited to `sf2claude`/`sf2chatgpt`, screenshots are kept apart from the tapes, and missing seed folders have a tested fallback.

## Deployment checks still to do (not source problems)

Neither player is built, no account is set up and nothing has been trained. That is a pending stage, not a defect.

1. Set up the administrator and the two OS accounts.
2. Build both workspaces from this commit. Recreate any older copy or confirm it is byte‑identical, because the setup script skips folders that already exist.
3. Pass the setup helper's isolation checks for both accounts:
   - neither account can read the operator's home or the other account's home;
   - `doctor` passes;
   - the shared assets can't be written;
   - each account has a private `TMPDIR`;
   - a practice game runs;
   - the CLI logins work.
4. Set `run_as` to `sf2claude`/`sf2chatgpt` and pass the finals screenshot check.
5. Review the players against §7, including that prompts are not passed on the command line. Then freeze and hash the approved folders.
6. Record the start‑state SHA‑1s.
7. Complete the full suite on this commit, including the ROM, video and screen tests.
8. Record each side's training time, practice count and model latency.

## Proposed `rules/SIGNOFF.md` text

> Independent Claude audit, round six (static review only; no tests run by the auditor), of commit `8a8122655cda6cc30ea19c2d9fa737b69845f076`: signed off. The round‑five blockers are corrected in source. A voided decision now settles each side's first reply received by a fixed cutoff, taken while the asks are still running, before they are cancelled, so a timely explicit down signal still being classified during the diagnostic wait is named and its seat's failure streak is reset. Any pause that names a down seat, including a frame‑cap pause, records `at_decision`, so resume resets exactly those seats. The earlier fixes still hold: EOF is stamped and queued before its descriptor is closed; a timely first reply is kept across the deadline by waiting for that reply rather than for a number of event‑loop turns; a second disconnect or explicit down during the diagnostic wait resets that seat; down times keep the earliest observation; reader settlement has no wall‑clock cutoff; the retained‑frame and tenth‑failure pauses rescan; and resume rebuilds the failure streaks. The SF2 adaptation (zero‑health play with 255 as the KO marker, exact button mapping and damage, seat‑neutral scoring and no‑winner bouts, PAL live and replay timing, SF2‑only accounts and screenshot isolation) is unchanged and fair. The rules and referee are fair to both seats and match each other. Three seat‑neutral low‑severity items are recommended for a later fix: the cut‑off for explicit signals versus `observed_at`, an exit first seen at the pause being stamped after it, and resume coverage in the new regressions. Before training and finals: set up and verify the isolated `sf2claude`/`sf2chatgpt` accounts, build both workspaces from this commit, set `run_as` and pass the finals screenshot check, review, freeze and hash the approved players, record the start‑state SHA‑1s, and complete the full test suite on this commit. MK sign‑offs do not carry over.