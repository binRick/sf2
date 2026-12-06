I'm withholding sign-off on `c95e962a719bf40f00a7f1139dea78aff941fddb`. All three round-three blockers are fixed in the source, and so are the earlier ones. But I found one new blocker of the same kind as round-three #3: when a decision is voided, a second player who goes down while the referee waits for the first player's reason is left out of the pause.

**How I checked:** I could only read files; I had no shell. I didn't run any tests, compute any hashes, or run the repro below, so every finding here comes from reading the code. The 354 tests (`2b42f17`), 361 tests (`581e6b4`), 180 focused checks and the long-reader/EOF and resume cases are your reported results; I haven't seen them run. No full-suite result exists yet for `c95e962`. I changed no files and looked at nothing outside this snapshot. I read `CHANGE.diff`, `RESOLUTION.md`, the round-three reports, the changed functions in `player.py`, `game.py`, `__main__.py` and `tape.py`, RULES §6, and `tests/test_decision_close.py`. For files the diff doesn't touch, I relied on earlier rounds.

## Round-three blockers rechecked

| # | Case | Status | Evidence |
|---|---|---|---|
| R3-1 | An earlier EOF versus a later exit callback | **Fixed** | `_mark_down` (`player.py:382-386`) now keeps the earliest time and its cause, whatever order the events arrive in. The exit watcher records the exit (`player.py:730`), waits for the reader, then drains (`:734-735`). The drain lowers the down time to the EOF's time (`:709`). The decision loop syncs both players before reading any down time (`game.py:343-346`), so it never judges on a half-updated state. The regression `test_decision_close.py:269-304` checks both callback orders in both seats: down time is the EOF's, cause is `stdout_closed`, and the decision is voided. One caveat: in its exit-first branch nothing pauses between recording the exit and draining, so it doesn't test the decision loop looking in between. The sync before judging covers that, apart from the narrow gap in L1. |
| R3-2 | A slow reader past five seconds | **Fixed** | The 5-second limit is gone (`player.py:493-504`). I found no way for the wait to hang. The stamped window covers only classifying one line of at most 64 KiB: too-deep nesting becomes a ValueError (`buttons.py:54-55`), huge integers are read in chunks (`buttons.py:35-46`), and passing the line on doesn't block. If the reader thread dies, its `finally` clears the stamp (`:650-652`). The regression `:170-199` now holds the reader for 5.1 s in both seats. |
| R3-3 | EOF during the retained frames plus a tenth failure | **Fixed** | `_lost()` (`game.py:460-474`) now syncs every player and rescans after waiting for reasons. With two seats that's at most three passes. The tenth-failure path uses it (`:325`). The regression `:202-266` (`during_frames=True`, both seats) touches the trigger at frame 6, checks the EOF is queued but not yet processed, runs all 12 frames, and expects pause `P1,P2`, `late`, and `{P1:0, P2:0}` after resume. |
| Earlier | Missed deadline then EOF counts as `late` | **Still holds** | `player.py:477-479` is unchanged. Lowering the down time only moves it to an earlier observed event, so an EOF after the deadline stays after it. |
| Earlier | Failure counts reset on resume | **Unchanged and correct** | `game.py:207-218`: the sides named in a pause have their counts reset after that pause's `at_decision`. |
| R1/R2 | Health 0, screenshot overlap, account binding, workspaces, PAL timing, scoring | **Unchanged since round three** | The diff touches none of `facts.py`, `match.py`, `workspaces.py`, `rom.py`, `menus.py`, `video.py` or `screen/`. `docs/RAM.md:43-44` now gives the exact damage values and both seats leading a KO, which closes my round-three L3. |
| R3 L2 | Refusals caught too broadly | **Fixed** | `__main__.py:101` now catches only the specific refusal types. The new types subclass `ValueError`, so the existing `except ValueError` in `match_cli:146` still catches them. A plain bug now shows its traceback (`test_screen_server.py:231-239`). |

## New blocking finding

**B1 — Medium (blocking): when a decision is voided, a second player who goes down while the referee waits for the first player's reason isn't named in the pause.**

- **Where:** `game.py:352` builds the list of down players once. The reason loop at `game.py:360-367` waits on `down_reason()`, which can take up to 0.3 s (`REASON_SETTLE_S`, `player.py:391-395`). It then names only players already on that list. `_decide` at `game.py:298-299` pauses with that set and never rescans. The round-three fix added the rescan only to `_lost()`.
- **Rules it breaks:**
  - The second player went down while the decision was still open, and the decision never closed. Under `RULES.md:262` that is a down.
  - `RULES.md:249` says the pause names "which player"; this one doesn't.
  - `RULES.md:245-247` says the down side's failure count restarts at 0; the omitted side's doesn't.
  - `RESOLUTION.md` says pause checks "rescan after awaiting diagnostic reasons"; this path doesn't.
- **Effect:**
  - It's the same as round-three #3: the omitted side keeps its old failure count after resume, so it can be paused for ten failures earlier than it should.
  - Scoring isn't affected.
  - Either seat can be the one left out, so there's no bias towards one side.
  - It happens only when the first player closes stdout but its process is still running, so the reason wait is active. A shared outage that knocks out both CLIs within ~50–300 ms is a plausible way to trigger it.
- **Repro (I wrote this; it hasn't been run):** in both seats:
  - Seat A uses `player(reply="(__import__('os').close(1), __import__('time').sleep(30))")`.
  - Seat B uses the same reply with `before=0.1`.
  - Run `answers, down = await g._ask_both(messages())`.
  - Expected: `set(down) == {'P1','P2'}`. Reading the code, `c95e962` should return only A.
  - At the `_decide` level, also give B a prior failure count (e.g. 3 from kept decisions), then assert that resume gives B 0.
- **Smallest fix (`game.py:298`):**
  ```python
  if down:
      for s, why in (await self._lost()).items():
          down.setdefault(s, why)
      return self._down(d, down, answers)
  ```
  Alternatively, rescan the down times in `_ask_both` after the reason loop, and repeat until nothing changes.

## Non-blocking findings

- **L1 — Low: EOF's timestamp and its hand-over aren't one step** (`player.py:650-654`).
  - **What happens:** `time.monotonic()` for the EOF is taken outside `_inbox_lock`, and the EOF is added to the queue afterwards in `_post`. If the reader thread is paused (by the Python interpreter lock or by waiting for that lock) in between, the decision loop can process the opponent's later reply and return with no one down.
  - **Effect:** a decision that the rules say is void would stand. That goes against `RULES.md:259-260` ("not the order in which the referee happens to look"). The window is microseconds to a few milliseconds, either seat can be affected, and scoring isn't changed.
  - **Fix:** under one lock, clear `_reading_since`, take `at = time.monotonic()` and add `("eof", at)`, then wake the loop.
- **L2 — Low: the new reason wording is blanked in training copies** (`tape.py:140-153`).
  - A down answer reason such as `exit:0 (first observed: stdout_closed)` matches neither the fixed reasons nor `_FIXED_REASON`, so `strip_sentences` empties it.
  - That hides more than needed, which is the safe direction, and it is symmetric.
  - **Fix:** allow an optional ` \(first observed: (stdout_closed|stdin_closed|exit:-?\d+)\)` suffix.
- **L3 — Low (you already know):** the live fight clock restarts on resume. It's display only.
- **Note:** the round-two point about macOS `ps` showing command lines still applies to the player review. Prompts shouldn't be passed as command-line arguments.

## SF2 adaptation and fairness

The diff changes no SF2-specific logic. These checks stand as reviewed in round three, by static review only:
- Health 0 stays playable; 255 is the KO marker.
- Button order LP/MP/HP/LK/MK/HK, with exact damage values.
- Scoring is based on counts, so credits on the same frame don't favour P1; drawn bouts can end with no winner.
- The live screen and the video encoder use the PAL core's frame rate.
- Accounts are limited to `sf2claude`/`sf2chatgpt`, and screenshot folders are kept apart from the tapes.

Every timing path I traced in this diff is symmetric between seats.

## Deployment checks still to do (not source problems)

Neither player is built, no account is set up and nothing has been trained yet; I haven't counted any of that as a defect.

1. Rebuild both workspaces from the final approved commit, because `referee/` has changed. The setup script skips workspaces that already exist.
2. Pass the setup helper's step-6 checks for both accounts:
   - neither account can read the operator's home or the other account's home;
   - `doctor` passes;
   - the shared assets can't be written;
   - each account has a private `TMPDIR`;
   - a practice game runs;
   - the CLI logins work.
3. Set `run_as` to `sf2claude`/`sf2chatgpt` in the operator's `sf2.toml`, then pass the finals screenshot check.
4. Review the players against section 7, then freeze and hash the approved folders.
5. Record the start-state SHA-1s.
6. Finish the full suite on the final commit, including the ROM, video and screen tests.
7. Record each side's training time, practice count and model latency.

## Proposed `rules/SIGNOFF.md` text

> Independent Claude audit, round four (static review only; no tests run by the auditor), of commit `c95e962a719bf40f00a7f1139dea78aff941fddb`: sign-off withheld. The three round-three blockers are corrected in source: the earliest observed down time and its cause are kept regardless of callback order, the wait for the stdout reader no longer has a wall-clock cutoff, and pause/scoring checks drain queued EOFs and rescan after diagnostic grace. Earlier SF2 fixes are unchanged: zero-health play, the 255 KO marker, exact button damage, seat-neutral scoring, PAL timing, screenshot isolation and SF2-only accounts. One blocker remains. When a decision is voided, a second player who goes down while the referee waits for the first player's reason is omitted from the pause (`referee/game.py:298-299, 352-367`), so its failure count is not reset on resume as `RULES.md` §6 requires. Rescan for down players before recording that pause, and add a regression in both seats. MK sign-offs do not carry over.

If B1 is fixed as above and a both-seat regression is added, I'd expect to sign off the corrected commit, with L1 and L2 recommended and the deployment checks above still required.
