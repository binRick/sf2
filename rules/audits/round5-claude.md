Reviewed commit: `40a434f4d9213f6c52ec2cb28334ba390a41ee17`

I'm signing off the source of `40a434f4d9213f6c52ec2cb28334ba390a41ee17`. All three round‑four blockers are fixed in the code, every earlier blocker still holds, and I found no new blocker. Everything below comes from reading the code: I only had file read and search tools, so I ran no tests, built nothing and did not check the hashes in `REVIEW.json`. The 354, 361 and 370 full‑suite passes and the 142 focused checks are your reported results. No full‑suite result exists yet for this commit.

I read `CHANGE.diff`, `RESOLUTION.md`, all eight earlier reports, the changed functions in `player.py` and `game.py`, the new and existing regressions in `test_decision_close.py`, and RULES §6. For modules the diff doesn't touch I relied on the earlier rounds. I changed no files and looked at nothing outside this snapshot.

## Round‑four blockers rechecked

| Case | Status | Evidence |
|---|---|---|
| **EOF recorded before the descriptor is closed** (ChatGPT R4‑1, and my R4 L1) | **Fixed** | On an empty read, the reader queues EOF inside the read loop, before the `finally` closes the descriptor (`player.py:643-646`, `:675-678`). `_post` takes the timestamp and adds the EOF to the queue in one step under the lock (`:713-718`). So an EOF stamped at time t is visible to any later look at the queue. The new test (`test_decision_close.py:370-419`, both seats) holds `os.close` in the reader thread while the other seat replies. On `c95e962` the EOF would have been stamped after that reply and the decision would stand; now it is voided. |
| **A timely first reply survives settlement crossing the deadline, with no event‑loop‑turn guess** (ChatGPT R4‑2) | **Fixed** | The five `sleep(0)` turns are gone. `_settle` now waits for the first answering line received by the time of the first down. If `reply_received_by(cutoff)` shows that line arrived by then, it waits for the ask itself to finish (`game.py:425-428`, `player.py:384-389`). That wait cannot hang: once the pending reply is done, both the normal path and the timeout path finish without further waiting (`player.py:513-516`). If the timeout fires before the ask wakes up, the timeout path picks up the already‑received line and judges it by its receipt time (`:476-480`). Lines from one reader are handed over in order, so stopping at the first one can't skip an earlier reply. New test: `:308-345`, both seats. |
| **A second down during the diagnostic wait is named in the pause** (my R4‑B1) | **Fixed** | The reason loop (`game.py:361-380`) now syncs both players, collects answers that finished during the wait, and recomputes down times on every pass. It stops only when no new side appears, so it runs at most two waits. An explicit `usage_limit`/`auth`/`unavailable` reply that arrives during the wait is caught the same way. New test: `:348-366`, both seats, with both an EOF and an explicit signal. |
| **Pause snapshot boundary** (new) | **Correct as documented** | `_pause` records `observed_at` and then syncs each player. Because the EOF timestamp and its queueing are one step, an EOF is included exactly when its stamp is at or before `observed_at`. That matches `RULES.md:281-283`. Test: `:422-446`. |

## Earlier blockers rechecked on this code

- **Earliest observation:** `_mark_down` (`player.py:391-395`) still keeps the minimum time and its cause. `sync()` now also records a process exit it sees (`:377-378`), but only after draining the queue first, and only if no down time is set yet. A later queued EOF can only lower the down time. I checked that this lowering can't flip a decision already ruled not void: any close time used was observed before that sync. The existing regression (`:269-304`) still holds, since `sync()` drains before it checks for an exit.
- **Slow reader beyond 5 s:** there is still no wall‑clock cutoff. `_watch_exit` still waits for the reader without the early stop (`:761`), so the 5.1 s test (`:170-199`) keeps its meaning.
- **EOF during the 12 retained frames plus a tenth failure:** unchanged. `_lost()` still rescans, and now only refreshes the wording of the reasons (`game.py:481`).
- **Missed deadline then EOF counts as `late`:** unchanged (`player.py:490-492`).
- **Resume:** the reconstruction of failure streaks is unchanged (`game.py:207-218`). The `observed_at` field doesn't affect it.
- **Seat fairness:** every changed path treats P1 and P2 the same way. When both seats go down they are both named, so the order the referee looks at them only changes the wording of the reasons.

## New findings (none blocking)

**N1 — Low: an exit seen at the pause boundary is stamped after the boundary** (`game.py:503-506`, `player.py:377-378`).
- **What happens:** `_pause` takes `observed_at` before it syncs. If asyncio recorded a process exit during the task‑cancel wait at the end of `_ask_both` (`game.py:385-388`), and no one has looked at it yet, `sync()` stamps it after `observed_at`. That seat is then left out of the pause.
- **When:** only if a child process keeps stdout open. Otherwise the exit's EOF is stamped first and the seat is included. The window is milliseconds.
- **Effect:** that seat's failure streak isn't reset on resume. It is seat‑neutral, and `RULES.md:257` ("sees") and `:281-283` (which only promise stdout closures) allow it.
- **Fix:** sync all players once, then take `observed_at`, then sync again.

**N2 — Low: a stuck pause has no `at_decision`** (`game.py:256`, `:209`).
- **What happens:** if an EOF arrives between `_lost()` at `:247` and `_pause("stuck", None)`, the snapshot names that seat. But resume only resets a named seat when the record has `at_decision`, so its streak isn't reset.
- **Why it matters:** `RULES.md:283` promises the reset. The window is microseconds, and only after 30000 frames.
- **Fix:** pass `at_decision=self.d` in the stuck call, or set it inside `_pause` when the down set isn't empty.

**N3 — Low, test gap:**
- The new settlement test (`:308-345`) holds a *duplicate* line. Nothing holds the opponent's *first* reply across the deadline, which was ChatGPT's exact R4‑2 setup.
- Reading the code, that case also passes: `_settle` waits for the reader, then for the ask.
- **Fix:** add the mirrored regression anyway.

**Still open from earlier rounds (Low):**
- **Training copies:** a reason with a `(first observed: …)` suffix is still blanked in training copies (`tape.py:144`). That hides too much rather than too little, and affects both seats equally.
- **Live clock:** the live fight clock still restarts on resume. It affects only the broadcast display.
- **Prompts in `ps`:** prompts passed as command‑line arguments are visible in `ps`. Check this when reviewing the players.

## SF2 adaptation and fairness

The diff changes nothing SF2‑specific: `facts.py`, `buttons.py`, `match.py`, `workspaces.py`, `menus.py`, `video.py`, `screen/` and `docs/RAM.md` are all untouched. The earlier reviews stand:
- Health 0 stays playable and 255 is the KO marker.
- Buttons LP/MP/HP/LK/MK/HK map to bits 1/9/10/0/8/11, with exact damage values tested on the ROM.
- Scoring uses round counts, so credits on the same frame don't favour P1, and drawn bouts can end with no winner.
- Both entrants get the same frozen facts and screenshot. Entrants swap between sets while P1/Ryu and P2/Ken stay fixed.
- Live screen and replay timing use the core's PAL frame rate.
- Accounts are limited to `sf2claude`/`sf2chatgpt`, and screenshot folders are kept apart from the tapes.
- Missing seed folders have a tested fallback.

## Deployment checks still to do (not source problems)

Neither player is built, no account is set up and nothing has been trained. That is a pending stage, not a defect.

1. Build both workspaces from this commit. `ops/setup-player-users.sh` skips workspaces that already exist, so earlier copies must be recreated or confirmed byte‑identical.
2. Pass the setup helper's step‑6 checks for both accounts:
   - neither account can read the operator's home or the other account's home;
   - `doctor` passes;
   - the shared assets can't be written;
   - each account has a private `TMPDIR`;
   - a practice game runs;
   - the CLI logins work.
3. Set `run_as = sf2claude` / `sf2chatgpt` in the operator's `sf2.toml`, then pass the finals screenshot check.
4. Review the players against §7, checking that prompts are not passed as command‑line arguments. Then freeze and hash the approved folders.
5. Record the start‑state SHA‑1s and confirm the shared copy matches the operator's.
6. Complete the full suite on this commit, including the ROM, video and screen tests.
7. Record each side's training time, practice count and model latency.

## Proposed `rules/SIGNOFF.md` text

> Independent Claude audit, round five (static review only; no tests run by the auditor), of commit `40a434f4d9213f6c52ec2cb28334ba390a41ee17`: signed off. The round‑four blockers are corrected in source: stdout EOF is timestamped and queued in one step before its descriptor is closed; a first reply received by the first down time is kept by waiting for that answer itself rather than for a number of event‑loop turns, including when settlement crosses the deadline; and a voided decision rescans for physical and explicit downs during the diagnostic wait, so every seat that went down is named and has its failure streak reset on resume. The earlier fixes still hold: earliest‑observation down times, no wall‑clock cutoff on reader settlement, the retained‑frame and tenth‑failure pause rescans, resume reconstruction, zero‑health play with 255 as the KO marker, exact button damage, seat‑neutral scoring and no‑winner bouts, PAL live and replay timing, screenshot isolation, and SF2‑only accounts. The rules and referee are fair to both seats and match each other, apart from two seat‑neutral low‑severity edge cases at the pause boundary (an exit only seen at the boundary; a stuck pause without `at_decision`) recommended for a later fix. Before training and finals: build both workspaces from this commit, pass the account isolation checks, set the designated `run_as` accounts and pass the finals screenshot check, review, freeze and hash the approved players, record the start‑state SHA‑1s, and complete the full test suite on this commit. MK sign‑offs do not carry over.