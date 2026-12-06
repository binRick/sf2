**I'm signing off the source of `6859eb70c60bcb562c6a5e70ac47c379396c8a23`.** ChatGPT's round-six blocker is fixed, every earlier blocker still holds, and I found no new blocker.

All of this comes from reading the code. I only had read and search tools, so I ran no tests, built nothing and couldn't check the SHA-256 values in `REVIEW.json`. The 354, 361 and 370 full-suite passes, the 142 focused checks and the deadline, EOF and resume regressions are your reported results. There's no full-suite result for this commit yet.

I read `CHANGE.diff`, `RESOLUTION.md`, the round-six reports from both sides, `_ask_both`, `_settle`, `_pause` and `_down` in `game.py`, the timing code in `player.py`, all of `test_decision_close.py`, the stuck-pause test and RULES §6. For unchanged modules I relied on rounds one to six, including round two. I changed no files and looked at nothing outside this snapshot.

## Round-six blocker (ChatGPT): one cutoff for both settlement and the pause record

**Fixed.**
- Each pass of the void-pause loop takes `pause_cutoff` once, while the asks still exist (`game.py:364`).
- It settles each side that has no answer yet through that cutoff, or through its own deadline if that came earlier (`:365-369`, `:428-444`).
- Answers from tasks that are already finished now count only if they were received by the cutoff (`:372-376`). This is the gap ChatGPT reproduced.
- Physical downs count the same way (`:377`).
- The final cutoff is handed to `_pause` (`:387`), which records it as `observed_at` and checks downs against it again (`:516-525`).

**ChatGPT's reproduction, traced on the new code** (a stale decision-4 line held in classification, then `auth`):
- **Same reader chunk, stamped by the cutoff `c`:** `caught_up(c)` waits for classification with no time limit (`player.py:506-521`). `reply_received_by(c)` is then true, so the `auth` answer is settled and the seat is named. Another pass follows, and the record uses that pass's cutoff.
- **Later chunk, stamped after `c`:** the reply isn't settled. Even if its task finishes before `:372`, the receipt filter drops it. No new seat appears, so the pause records `c` and the signal falls outside it.
- **Result:** whether the reader is released immediately or on the next callback, and whichever seat closes first, the outcome depends only on the receipt stamp against the recorded boundary. Callback order no longer matters, so both seats get the same pause and resume streaks.

**Hang and empty-pause checks.**
- The loop has at most three passes with two seats, because each pass either adds a seat or returns.
- On the first pass the seat that caused the void is always named, since its time is at or before `pause_cutoff`. So `_ask_both` never returns an empty `reasons` with a stored boundary.
- `_decide` always passes a stored boundary straight into `_pause` (`:297-299`). Stuck pauses and tenth-failure pauses, scoring and start-up pauses don't set one, so they use the current time (`:518-519`). A stale boundary can't carry over to a later pause.

## Round-four blockers rechecked

| Case | Status | Evidence |
|---|---|---|
| EOF stamped and published before the descriptor is closed | **Holds** | The empty read posts EOF (`player.py:643-646`). `_post` stamps and queues it in one step under the lock (`:713-718`), before `os.close` (`:675-678`). Because of that one step, any EOF stamped by `pause_cutoff` is already queued for the sync at `game.py:370`. Test: `test_decision_close.py:369-419`. |
| A timely first reply survives settlement crossing the deadline, without counting event-loop turns | **Holds** | `_settle` waits for the actual first reply (`game.py:432-441`). The timeout path judges a line by its receipt time (`player.py:476-480`, `:501`). The new filter can't drop it: its receipt is at or before the deadline, which is at or before the cutoff. Test: `:307-346`. |
| A second disconnect or explicit down during the diagnostic wait resets that seat | **Holds** | A down during the 0.3 s wait comes before the next pass's cutoff, so it appears as a new seat. `_down` writes `at_decision`, and resume resets every named seat (`game.py:207-218`). Tests: `:349-366` and `:449-476`. |

## Earlier blockers (unchanged code)

- **Earliest observation:** `_mark_down` keeps the minimum time and its cause (`player.py:391-395`). Test: `:269-304`.
- **Long reader:** catch-up has no wall-clock limit (`:506-521`). The 5.1 s test still applies (`:170-199`).
- **Retained frames plus a tenth failure:** `_decide` rescans with `_lost()` (`game.py:322-326`, `:484-498`). Test: `:202-266`.
- **Frame-cap pause and resume:** `at_decision` is set whenever a seat is named (`:527-528`). Tests: `test_game.py:314-320` and `test_decision_close.py:422-447`.
- **Resume:** the rebuild in `_open_tape` (`:195-235`) is unchanged.

## New findings (none blocking)

**N1, Low–Medium: the regression asked for in round six is missing.**
- The new test (`test_decision_close.py:478-493`) plants a boundary and calls `_pause('stuck', None)` directly. It proves `_pause` uses the boundary, but that combination never happens in a real game.
- Nothing covers the new filter at `game.py:372-377`. Nothing checks that a void pause's `observed_at` equals the cutoff from `_ask_both`. No test goes through resume after a stale line ahead of `auth`.
- From reading the code, these cases pass.
- **Suggested test:** reuse the stand-in setup from `:271-304`. Give seat A a queued EOF. Wrap `g._settle` so that on the last pass it queues an `auth` line for seat B stamped after the cutoff, and drains it so B's task finishes before `:372`. Check that B is not named, that `observed_at` is earlier than B's receipt, and that resume keeps B's seeded streak. Run it for both seats, plus a second version stamped before the cutoff, where both seats are named and both streaks reset.

**N2, Low: the pause record's `answers` can disagree with its player list.**
- A side's task can finish after the cutoff with `received=None` (an exit seen after the cutoff, or its deadline passing during a long settle). The filter at `:372-376` keeps it, while `:377` correctly leaves the seat unnamed.
- So the record can show a `down` or `late` answer for a seat it doesn't name, depending on scheduling.
- Streaks are unaffected: void decisions count no failures, and resets come only from `player`.
- **Fix:** also drop `received=None` answers whose seat's `down_at` is later than the cutoff, or whose deadline is later than the cutoff.

**N3, Low: RULES.md is narrower than the code.**
- RULES.md:281-283 only mentions stdout closures through `observed_at`. The code applies the same boundary to exits it has seen and to explicit signals.
- **Fix:** add one sentence saying exits, write failures and `error` signals are included through `observed_at` and judged by their receipt or observation time.

**Still open from earlier rounds (Low, the same for both seats):**
- An exit first noticed by `sync()` gets a timestamp after the boundary (`game.py:370`, `:521-522`). That is consistent with RULES:257, which times a down from when the referee sees it.
- Recovered pause records have no `observed_at` (`:223-226`). This is ChatGPT's round-six Low item; it needs a line in RULES.
- In training copies, reasons with a `(first observed: …)` suffix are blanked (`tape.py`). That hides too much, not too little.
- The live fight clock restarts on resume. Only the broadcast display is affected.
- Check that prompts don't show in `ps` when the players are reviewed.

## SF2 adaptation and fairness

This diff only changes adjudication code that treats both seats the same, plus one test and the audit records. My earlier SF2 conclusions stand:
- The target is European v1.0 PAL, three-star Turbo, equal handicaps, with P1 Ryu and P2 Ken.
- LP/MP/HP/LK/MK/HK map to bits 1/9/10/0/8/11, and exact per-button damage is tested on the ROM.
- Health 0 stays playable and 255 marks a KO.
- Scoring uses round counts, so both counters changing on the same frame doesn't favour P1. Drawn rounds credit both seats, and bouts can end with no winner.
- Both seats get the same frozen facts and screenshot, and the entrants swap seats between sets.
- The live screen and replays use the core's PAL frame rate.
- Only the `sf2claude`/`sf2chatgpt` accounts are allowed, screenshots are kept apart from the tape, and both seed placeholders are tracked with a tested fallback.

## Deployment checks still to do (not source problems)

Neither player has been built, no account is set up and nothing has been trained. That is a stage still to come, not a defect.

1. Set up the administrator and both OS accounts.
2. Build both workspaces from this commit. Recreate any older copy or confirm it is byte-identical.
3. Pass the setup helper's isolation checks for both accounts:
   - neither account can read the operator's home or the other account's home;
   - `doctor` passes;
   - the shared assets can't be written;
   - each account has a private `TMPDIR`;
   - a practice game runs;
   - the CLI logins work.
4. Set `run_as` and pass the finals screenshot-directory check.
5. Review the players against §7, then freeze and hash the approved folders.
6. Record the start-state SHA-1s.
7. Complete the full suite on this commit, including the ROM, video and screen tests. Ideally add the N1 regression first.
8. Record each side's training time, practice count and model latency.

## Proposed `rules/SIGNOFF.md` text

> Independent Claude audit, round seven (static review only; no tests run by the auditor), of commit `6859eb70c60bcb562c6a5e70ac47c379396c8a23`: signed off. The round-six blocker is corrected in source: a voided decision fixes one cutoff while both asks still exist, settles each seat's first eligible reply through that cutoff or its earlier deadline, filters already-finished answers and physical downs by the same cutoff, and records that cutoff as the pause's `observed_at`, so an explicit down signal yields the same pause record and resumed failure streaks regardless of callback order or seat. The earlier fixes still hold: EOF is stamped and queued before its descriptor is closed; a timely first reply survives settlement across the deadline by waiting for that reply rather than for a number of event-loop turns; a second disconnect or explicit down during the diagnostic wait is named and resets that seat; down times keep the earliest observation; reader settlement has no wall-clock cutoff; tenth-failure and retained-frame pauses rescan; frame-cap pauses that name a seat record `at_decision`; and resume rebuilds the failure streaks. The SF2 adaptation (zero-health play with 255 as the KO marker, exact button mapping and damage, seat-neutral scoring and no-winner bouts, PAL live and replay timing, SF2-only accounts and screenshot isolation) is unchanged and fair. The rules and referee are fair to both seats and match each other. Recommended low-severity follow-ups: an end-to-end mirrored regression of the round-six reproduction through resume, excluding post-cutoff `down`/`late` answers from void pause records, and documenting that `observed_at` also bounds exits and explicit signals and that recovered pauses have no `observed_at`. Before training and finals: set up and verify the isolated `sf2claude`/`sf2chatgpt` accounts, build both workspaces from this commit, set `run_as` and pass the finals screenshot check, review, freeze and hash the approved players, record the start-state SHA-1s, and complete the full test suite on this commit. MK sign-offs do not carry over.