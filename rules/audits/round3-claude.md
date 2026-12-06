I can sign off the source at commit `581e6b4b0b8a42cc0e3b06d6d8a5a9a066cacdc1`. All three round-two items and all earlier blockers are fixed, and I found no new blocker. I found three low-severity issues that don't block.

**How I checked.** I only read files; I had no shell. So:
- I did not run any tests or compute any hashes.
- The snapshot has 83 tracked files, matching the 83 entries in `REVIEW.json`, including `AGENTS.md` and both `players/*/.gitkeep`. I did not check their hashes.
- The 334 Python checks and 14 screen tests on the first version, and the focused passes on this commit, are what the operator reported. I haven't seen the full run.
- The fix touches only `player.py`, `game.py`, `__main__.py`, `RULES.md` and tests. For files it didn't touch, I spot-checked rather than re-reading them in full.
- I changed nothing and opened nothing outside this snapshot.

## The three round-two items

### 1. A process exit could erase a reply the referee had already received — fixed
- **Change:** when the exit watcher sees the player's process has ended, it now records the time, then waits for the stdout reader to finish any bytes it received up to that time, then takes in those lines. Only after that does it mark the pending answer as "no answer" (`player.py:718-726`, `_down(..., resolve=False)` at `:735-742`).
- **Why it works:** the reader stamps each chunk under the lock before it parses it (`:617-618`), and the wait (`:485-494`) holds until that stamp is cleared or is later than the exit time. A reply line received before the exit is therefore delivered first, and the later "exited" signal does nothing.
- **Other paths:** the decision loop's own wait for the exiting side does the same reader catch-up before checking (`game.py:412-417`). A failed write to the player now settles the same way (`player.py:460-464`).
- **Test (not run by me):** `test_decision_close.py:170-198`, in both seats. The reader is held mid-parse until after the exit is seen; the test asserts both replies count as `ok`, the decision stands, and the reply's receipt time is before the down time.

### 2. A tenth failure could hide the other seat's disconnect — fixed
- **Change:** `game.py:325` adds every seat already seen as down to the pause. The pause then names `P1,P2`, and resume resets both failure counts (`game.py:207-218`).
- **Test (not run by me):** `test_decision_close.py:201-238` replays ChatGPT's exact case in both seats: 4 vs 9 failures, then a stdout close after the deadline. It asserts all 12 frames run, the pause names both seats, the answer is recorded as `late`, and resume gives `{P1: 0, P2: 0}`.
- A narrower version of this remains (L1 below).

### 3. A missed deadline followed by EOF was recorded as `down` — fixed
- **Change:** `player.py:469-471` now returns `late` when the down time is after the deadline. That matches RULES.md §5 ("No answer within 20 seconds is late"), and the screen counts it as late (`screen_state.py:54`).
- **Tests:** they now require exactly `late` (`test_decision_close.py:140, 163`).
- **Side effect checked:** the decision still closes at the deadline, so whether it stands or is voided is unchanged.

## Earlier blockers on this commit

| Finding | Status |
|---|---|
| Health 0 treated as a knockout (my round 1, B1) | Closed. `facts.py:133-135, 149-158` unchanged. |
| Stdout closing after the deadline voided a decision (ChatGPT round 1) | Closed, and the test is now stricter (`late` only). |
| Screenshot folder could overlap the private tapes | Closed. `match.py:60-93, 342-343` unchanged. |
| Cleanup could act on accounts other than the two SF2 ones | Closed. `player.py:79-99, 269-273` and `match.py:96-139` unchanged. |
| Workspaces couldn't be built from tracked files | Closed. `workspaces.py:83-87`, and the `.gitkeep` files are present. |

The round-two non-blocking items are also addressed:
- **Button mapping:** the test now checks exact damage per button: LP 6, MP 23, HP 31, LK 13, MK 23, HK 36 (`test_facts_rom.py:103-108`). Swapping punches and kicks would fail it.
- **Draws after a knockout:** now tested with either fighter ahead (`test_facts_rom.py:111-131`).
- **Rules text:** `RULES.md:58-60` now matches the scoring code (`_Rounds.winner`, `game.py:100-103`): a winner needs at least two rounds and strictly more than the opponent.
- **Clean refusal:** a screenshot-folder refusal partway through a match now prints `refused:` instead of a traceback.

**SF2 checks:**
- **Scoring:** credits on the same frame don't favour P1, because the winner comes from counts, not order.
- **PAL timing:** both the live screen (`screen.js:35, 50`) and the video encoder (`video.py:63`) use the core's frame rate, not 60 fps.
- **Isolation:** player workspaces get only `RULES.md`, `referee/`, `screen/` and `scripts/`, with screenshots beside the tapes and no `run_as` (`workspaces.py:15-17, 39`). `AGENTS.md` is never copied into them.

## New findings (none blocking)

**L1 — Low: the tenth-failure pause can still miss a disconnect that happens while the 12 frames run.** `game.py:304-325` doesn't hand control back to the event loop between the end of asking and `_lost()`, so a stdout close stamped during the frames hasn't been processed yet. `_loop` does give control back first (`game.py:246`), so without a tenth failure the same disconnect would be caught.
- **Path (static, not run):** seat A has 9 failures and sends a broken reply. Seat B has k ≥ 1 failures, sends a broken reply, then closes stdout during the frames. The pause names only A, and B resumes with k+1 failures instead of 0, which breaks `RULES.md:245-247`.
- **Impact:** it only changes when a later pause happens, never a game result. The window is a few tens of milliseconds and it affects both seats equally.
- **Fix:** before `game.py:325`, add `await asyncio.sleep(0)` and `p.sync()` for each player. Test it with a `Counter.step` that sleeps, so B's close lands during the frames.

**L2 — Low: `__main__.py:99` catches every `ValueError`.** That includes JSON errors from a damaged tape and genuine referee bugs, which now print `refused: …` with no stack trace.
- **Fix:** catch only `ShotsRootError`, `EntrantError` and a dedicated error class raised at `tape.py:40`, or print the traceback for anything else.

**L3 — Docs only:** `docs/RAM.md:41-44` still says the damage test checks "increasing strength order" and covers only P1 knockouts. Both are out of date now.

**Notes (no action needed):**
- When the referee's event loop is busy, an exit is recorded at the moment the referee sees it, which can make an early exit count as `late`. That is what `RULES.md:257-260` defines, and it treats both sides the same.
- My round-two O5 still applies: macOS `ps` shows other users' command lines, so the player review should check that prompts aren't passed as command-line arguments.

## Deployment checks still to do (not source problems)

No player is built, no account is set up and no training has happened; I haven't treated any of that as a defect.

1. **Rebuild the workspaces from a clean checkout of `581e6b4`.** `RULES.md` and `referee/` have changed, and `ops/setup-player-users.sh:93` skips any workspace that already exists. `RULES.md` should match the `REVIEW.json` hash `96c72435c922…`; the `e74edc90…` hash given in round two is out of date.
2. **Pass every step-6 check in the setup script for both accounts:**
   - neither account can read the operator's home or the other account's home;
   - `doctor` passes;
   - the shared assets can't be written;
   - each account has a private `TMPDIR`;
   - a practice game runs;
   - the `claude` and `codex` logins work with the fixed models on low effort.
3. **Set `run_as` to `sf2claude` / `sf2chatgpt` in the operator's `sf2.toml`,** then pass the finals screenshot check against `/Users/Shared/sf2-shots` (operator-owned, mode 755).
4. **Review players against section 7,** including the command-line prompt point. Then freeze and hash the approved player folders and confirm neither account can read the other's.
5. **Record the start-state SHA-1s,** and confirm the shared states match the operator's copy without re-running `boot`.
6. **Finish the full test suite on this commit,** including the ROM, video and screen tests.
7. **Record each side's training time, practice count and model latency.**

## Proposed `rules/SIGNOFF.md` text

> Independent Claude audit, round three (static review only), of commit `581e6b4b0b8a42cc0e3b06d6d8a5a9a066cacdc1`: signed off. The rules and referee are fair to both sides and match each other for SF2 Turbo (European v1.0 PAL, three-star Turbo, equal handicaps, Ryu/Ken). The round-two blockers are fixed: an observed exit now waits for reply lines already received before resolving a pending answer, a tenth-failure pause names every seat already seen as down so both failure counts reset on resume, and a missed deadline followed by EOF is recorded as late. Earlier fixes are unchanged: zero health is playable and 255 is the knockout marker, scoring gives no seat bias and needs at least two rounds and strictly more than the opponent, the six buttons have exact damage checks, timing uses the core's PAL rate, screenshot folders are kept apart from the tapes, and cleanup is limited to the `sf2claude` and `sf2chatgpt` accounts. Three low-severity items are recommended but not required: process events before the tenth-failure pause check, narrow the refusal catch in `__main__.py`, and update `docs/RAM.md`. I did not run the tests. Before training and finals, the operator must: rebuild both workspaces from this commit, pass the setup helper's isolation checks, set the designated `run_as` accounts and pass the screenshot check, review then freeze and hash the approved player folders, record the start-state SHA-1s, and complete the full test suite. MK sign-offs do not carry over.
