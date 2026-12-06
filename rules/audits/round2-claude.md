# Round-two audit of SF2 AI Fight, commit `2b42f17b23d2475517804c72bfc75f1160f672b4`

**Verdict: I can sign off this commit's source.** All five blockers from round one are fixed in the code and rules, and I found no new blocker. Some deployment checks are still needed before training and the finals; they're listed below. They are setup steps, not defects in the source.

**How I checked.** I could only read and search files in this session. I couldn't run tests, use a shell, or compute file hashes, so everything here is from reading the code and tests. Specifically:
- I did not check the SHA-256 hashes in `REVIEW.json` against the files.
- The 334 + 14 test results from round one and the focused fixes that passed are operator-reported. I didn't run them.
- The full test run that's in progress isn't covered by anything I say here.
- I looked at the two menu screenshots in `docs/media/`.
- I made no changes. I opened nothing outside this snapshot and no MK files.

## Prior blockers, rechecked on this commit

| Prior finding | Fix | Static result | Test covering it (not run by me) |
|---|---|---|---|
| **Claude B1:** health 0 was treated as a knockout | `facts.py:154-155`: the referee sees a knockout only when the raw health byte is outside 0–176, i.e. the 255 marker. `facts.py:128` keeps a fighter on 0 playable. Health shown to players is still capped at 0 (`facts.py:133-135`). `RULES.md:137-138` explains this. | **Closed.** The earlier repro (`0x730 = 0`, state 10) now reads `fighting`. A 255 reads `round_over`, as before. | `test_facts_rom.py:86-100`, both seats. It writes 0 into the game's memory, then checks the round stays live and the fighter can still move. |
| **ChatGPT #1:** stdout closing after the deadline voided a finished decision | `player.py:464-467` keeps each side's deadline after its request ends. `game.py:406-409` now waits for that request to finish (it has a time limit), instead of only 5 event-loop turns. | **Closed.** See the trace below. | `test_decision_close.py:148-167`, both seats. The process stays alive, closes stdout about 70 ms after its deadline, and the event loop is blocked across it. |
| **ChatGPT #2:** private tape could end up in the screenshot folder | `match.py:77-78` rejects a match folder inside the screenshot root (`:73-76` already rejected the reverse). `:79-82` rejects a screenshot folder whose resolved path leaves the root. `:83-93` checks each existing folder from the root down: both players must be able to read it and must be confirmed unable to write it. An unclear sudo result counts as a refusal. `match.py:342-343` repeats the check before every game. `tape.py:38-40` adds a separate guard. | **Closed.** The round-one layout (`/Users/Shared/sf2-shots/finals-1`) is refused at `:77`, before `match.json` is saved or any permissions change. | `test_match.py:467-482` (start and resume, checks no file modes changed), `:485-495` |
| **ChatGPT #3:** finals cleanup accepted accounts unrelated to SF2 | `player.py:76-82`, `:90`, `:98`: commands that run as, or kill every process of, a player's account only accept `sf2claude` or `sf2chatgpt`. `player.py:271-272` and `match.py:117-118` tie each entrant to its own account, so swapped accounts are refused. | **Closed.** In the finals, `verify_finals_entrants` runs before the first cleanup (`match.py:325`), on both start and resume. In practice the guard at `require_sf2_user` raises before any `sudo` command runs. | `test_match.py:452-464`: MK-style, unrelated and swapped names, start and resume, and cleanup is never called. `test_player.py:605` |
| **ChatGPT #4:** workspaces couldn't be built from tracked files | `workspaces.py:83-87` creates an empty `players/<side>/` when there's no seed folder. Both `.gitkeep` files are in this snapshot (`REVIEW.json:13-14`). `RUNBOOK.md:4-5` now sets up the SF2 accounts before handing over workspaces. | **Closed.** | `test_workspaces.py:107-119`: builds both workspaces from a source with no `players/` folder, and compares the `RULES.md` bytes. |

**Trace of the deadline fix.** Setup: P1 replies at t₁, before its deadline D. P2 stays alive and closes stdout at D+ε. The event loop is blocked across D.
1. P2's end-of-output handling sets `down_at = D+ε` and resolves P2's pending request as "exited".
2. Inside `_settle`, `p.deadline` (D) is still set and is ≤ the first down time (D+ε). So the referee waits for P2's request to finish, about 0.3 s for the exit-reason check.
3. P2's answer comes back `down`. `_closes_at` gives `min(D+ε, dispatched + timeout) = D`, so the decision closed at `max(t₁, D) = D`.
4. P2's down time (D+ε) is after D, so the decision is not void. Its frames run with P2 doing nothing.
5. On the next loop, `_lost()` (`game.py:247-249`) pauses the match after those frames. This matches `RULES.md:264-265`.

The kept deadline is never out of date when `_settle` reads it. `ask` sets it at `player.py:449` before its first wait, and `_ask_both` always yields once (`game.py:340`) before judging anything.

**Round-one non-blocking items.** All addressed except one partial:
- **Fixed:** PAL live screen, "about 10 minutes", the rule for both fighters reaching 2 rounds, facing wording, spear example replaced, `AGENTS.md` present, no-winner repeats documented in the runbook.
- **Live screen detail:** `game.py:167-168` sends `emu.fps` and the decision length to the screen. `screen_state.py:148` puts fps in the state, and `screen.js:35,50-52` uses it for both pacing and the clock. Before the first game the screen shows a 60 fps placeholder, but it's replaced before any frame is shown.
- **Round credits:** per-frame ROM tests now cover 0–0→1–1 on a single frame, 1–0→1–1, and 1–1 ending with no change (`test_facts_rom.py:49-63,112-129`).
- **Turbo and handicaps:** `setup-speed.png` shows **TURBO ★★★**, and `setup-handicap.png` shows the same attack level for 1P Ryu and 2P Ken.
- **Partial — attack order (N5):** see O1.

## New findings (none blocking)

**O1 — Low, test gap. The attack-strength test can't catch a swap of HP and HK, or of punches and kicks.**
- `test_facts_rom.py:103-109` only checks that damage increases within the punches and within the kicks.
- Measured damage is 6/23/31 for punches and 13/23/36 for kicks (`docs/RAM.md:44`). With L and R swapped, it would be 6/23/36 and 13/23/31. Both still increase, so the test still passes.
- The mapping itself is correct when I read the code: bits 1/9/10/0/8/11 (`buttons.py:15-19`, `test_buttons.py:7`) match libretro's Y/X/L/B/A/R, which is SF2 Turbo's default SNES layout. It's also the same for both seats.
- **Fix:** assert the exact measured damage per button (for example HP = 31 and HK = 36 from that range), or a per-button animation or move value.

**O2 — Low, test gap. Draws after a knockout are only tested with P1 ahead.**
- `test_facts_rom.py:112-129` covers P1 KO followed by draws (1–0→1–1).
- **Fix:** add the mirror case, P2 KO then draws (0–1→1–1), so the ROM's draw credit is shown to be the same for both seats.

**O3 — Low, rules clarity. `RULES.md:58-59` describes a 1–0→2–1 draw credit that the ROM wasn't seen to make.**
- What was measured is 1–0→1–1 and then no winner (`docs/RAM.md:41-42`).
- The sentence is accurate about what the referee would do, but a player might read it as "stall for draws when 1–0 up". It's the same for both sides, so it's a clarity problem, not a fairness one.
- **Fix:** add "observed on this ROM: a draw after 1–0 credits only the trailing fighter (1–1), and the bout then ends with no winner."

**O4 — Low, robustness. A refusal from the before-each-game screenshot check isn't caught cleanly.**
- If that check refuses partway through a match (`ShotsRootError`, or the `ValueError` from `tape.py:40`), `_run` (`__main__.py:97-101`) doesn't catch it. The operator gets a traceback instead of `refused:`.
- The result is safe: no game has started, `match.json` is already saved, and resuming checks again.
- **Fix:** catch `ValueError` next to `StalePlayerError`.

**O5 — Observation, isolation enforced only by the rules. On macOS, `ps` shows other users' command lines.**
- A player that puts its prompt in a CLI argument exposes its fixed prompt to the other account. `RULES.md:311-312` bans looking at the other player's processes, so this is a rule rather than a technical barrier.
- **Suggestion:** at the section 7 review, check that both players send prompts through stdin or a file, not argv.

## Deployment checks still pending (not source blockers)

No player has been built and the OS accounts aren't set up yet. These are steps still to do, not problems in the code.

1. **Run the setup helper from a clean checkout of this signed commit.** `ops/setup-player-users.sh:93` skips any workspace that already exists (`"$DEST exists, leaving it"`). Any copies prepared earlier (for example from `73576c9`) must be recreated or confirmed byte-identical. `rules/RULES.md` should have SHA-256 `e74edc90…`, and `referee/` should match the reviewed files.
2. **All of the helper's step-6 checks pass for both accounts:**
   - neither account can read the operator's home or the other account's home;
   - `doctor` passes;
   - the shared assets can't be written;
   - each account has a private `TMPDIR`;
   - a practice game runs;
   - the Claude and Codex logins work with the specified models and low effort.
3. **In the operator's `sf2.toml`, set `run_as = "sf2claude"` / `"sf2chatgpt"`.** Then confirm the finals pre-check passes on the real machine: `sudo -n -u sf2* /bin/test -r/-x/-w` against `/Users/Shared/sf2-shots`, which should be operator-owned with mode 755.
4. **Freeze the approved player folders after the section 7 review.** The referee doesn't hash or pin them, and each account can still write its own workspace. Options: record a tree hash, or make the code read-only while keeping a writable data subfolder, since `RULES.md:284-286` allows history on disk. Approved folders must not be readable by the other account's user or group.
5. **Record the SHA-1s of the start states,** and confirm `/Users/Shared/sf2-assets/states` matches the operator's `states/`. Players practise on one copy and the finals use the other, so `boot` must not be re-run in between.
6. **The full test run, including the ROM tests,** should pass on this commit. It's operator-reported as underway; I haven't seen the result.
7. **Record each side's training time, practice count and model latency,** as `RUNBOOK.md:16` requires.

## Proposed `rules/SIGNOFF.md` text

> Independent Claude audit (round two, static review only) of commit `2b42f17b23d2475517804c72bfc75f1160f672b4`: signed off. The rules and the referee are fair to both sides and match each other for SF2 Turbo (European v1.0 PAL, three-star Turbo, equal handicaps, Ryu/Ken). This covers zero health as a live fighter with 255 as the knockout marker, simultaneous and post-knockout draw credits with no seat bias, no-winner games, the six attack mappings, seat and character swaps, the deciding game's coin flip, live and replay timing at the core's PAL rate, decisions that stand when a player goes down after the deadline, screenshot folders kept apart from the private tapes and not writable by players, and cleanup limited to the `sf2claude` and `sf2chatgpt` accounts. I did not run the tests myself. Before training and the finals, the operator must: build both workspaces from this commit, pass the setup helper's isolation checks, set the designated `run_as` accounts and pass the finals screenshot pre-check, freeze and hash the approved player folders, record the start-state SHA-1s, and complete the full test suite. MK sign-offs do not carry over.
