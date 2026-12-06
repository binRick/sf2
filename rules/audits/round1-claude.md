I couldn't run anything in this session (I had only file read and search tools), so every finding below comes from reading the code and tests. The test counts you quoted (334 Python checks, 14 screen tests) are the operator's report; I did not run them.

# SF2 AI Fight: independent audit of commit `73576c952dc5d2de1af72ea90b3c1906786c451b`

**Verdict: no sign-off yet.** One blocking issue remains: the referee treats a fighter on exactly 0 health as knocked out, while the game may still be running the round. Every other finding is non-blocking.

## Blocking

### B1. Health 0 is treated as a knockout, so the referee can stop asking during a live round
- **Where:** `referee/facts.py:128` (`state == "live" and min(health) > 0`), `referee/facts.py:133-135` (any byte above 176 becomes 0), `referee/game.py:255-257` (no input when the phase isn't `fighting`). The facts definitions in `rules/RULES.md:133-134` don't cover this case.
- **Why it matters:** `docs/RAM.md:9` and `:17` show the game marks a knockout with the value 255, not 0. In SF2's engine a knockout normally happens only when health goes below zero, so a fighter left on exactly 0 is probably still standing. If so:
  - The facts report the phase as `round_over` while the game still has the round live.
  - The referee stops asking and runs the rest of the round with no buttons for both sides, until the clock runs out.
  - The fighter on 0 then loses on time, even though one more hit from them could have won the round.
- **Impact:** This can change who wins a round. It breaks the rule "every 12 frames while the game accepts input" (`RULES.md:34`, `:46`). Either seat can hit it, so it's not biased toward one side, but it is a mismatch between the rules and the code.
- **Reproduction, no ROM needed:**
  ```python
  from referee.facts import read_facts, Phase
  ram = bytearray(128 * 1024)
  ram[0xc6] = 10; ram[0x530] = 176; ram[0x730] = 0; ram[0x18f3] = 0x50
  assert read_facts(bytes(ram)).phase == Phase.ROUND_OVER   # the referee stops asking
  ```
- **ROM test to settle it:**
  1. From `start_ss` plus `FIGHT_READY`, write `0x00` to WRAM `0x730` through the `retro_get_memory_data(MEMORY_SYSTEM_RAM)` pointer (`ctypes.memmove`).
  2. Step 60 frames with P2 holding `left`.
  3. If byte `0xc6` stays 10, `0x730` stays 0 and P2's x changes, the game treats 0 as alive.
  4. A second version: set `0x730` to the measured fierce damage, land the fierce from `test_hits_and_clock`, and check whether the byte reads 0 or 255.
- **Smallest fix:**
  - In `_phase`, count a knockout only when the raw health byte is above `max_health` (the 255 value). Keep `fighting` when the state is live and neither byte is 255.
  - Add one line to `RULES.md` §3 "The facts": "`health` 0 with phase `fighting` is a fighter still standing; a knocked-out fighter shows 0 and the phase leaves `fighting`."
  - If the ROM test instead proves 0-while-alive can't happen, record that test in `docs/RAM.md`. This finding then closes with no code change.

## Non-blocking

### N1 (medium, display only): the live screen assumes 60 fps
- **Where:** `referee/screen_server.py:202`, `:257`, `:259` (`start_screen` never passes the emulator's fps, so it defaults to 60.0); `screen/screen.js:6` (`FRAME_MS = 1000/60`) and `:36` (`/ 60`).
- **Effect:** On the live broadcast, the fight-time clock shows about 5/6 of the real game time, and frames play about 20% too fast. The live screen and the replays disagree.
- **What's correct:** Replays and video do follow PAL. `replay/rerun.py:54` uses `meta["fps"]`, and `replay/video.py:63` uses `emu.fps` with the core's own audio samples. Only the live screen is wrong.
- **Tests miss it** because they use 60.0 (`tests/test_match.py:251`, `tests/test_screen_state.py:26`).
- **Fix:** Pass the emulator's fps into `Publisher` (or carry it in `GameSpec` / `game_started`), put it in the screen state, and pace `screen.js` from that value.

### N2 (low, rules text): NTSC arithmetic left in RULES
- `RULES.md:261` says "30000 frames (about 8 minutes of game time)". At 50.00698 fps that is 599.9 s, about **10 minutes**. The 30000 itself is correct (`game.py:23`). Fix the wording.

### N3 (medium, test gap): simultaneous round credits after the first pair aren't proven on the ROM
- **What's checked:** If both counters change on the same frame, the scoring can't favour P1. A credit to both sides is added together, and a winner needs at least 2 rounds and strictly more than the other (`game.py:95-103`). The 2-2 case has a unit test (`tests/test_facts_rom.py:59-65`).
- **What isn't:** `facts.py:124` ends the game the first frame either counter reaches 2. If the game ever raised P1's counter one frame before P2's (from 1-1, say), the referee would give the game to P1 at 2-1.
- `docs/RAM.md:22` says the 0→1 credit happens on one frame, but `test_repeated_full_health_draws_follow_rom` checks only the final counts.
- **Suggested tests:**
  - Assert per frame that both counters change on the same frame.
  - Add ROM paths: round 1 P1 KO, round 2 P2 KO, round 3 tied timeout, then assert the result. Do the same for round 1 KO followed by draws.

### N4 (low, rules clarity): both fighters reaching two rounds isn't covered
- `RULES.md:56-57` doesn't say what happens when both reach two rounds together (the code records no winner), or when a draw credit lifts the leader from 1-0 to 2-1 (the code gives the game to the leader).
- Add one sentence covering both cases.

### N5 (low, test gap): the six attack mappings aren't fully proven
- The mapping in `buttons.py:15-19` and `RULES.md:182` matches the SNES SF2 Turbo default: Y jab, X strong, L fierce, B short, A forward, R roundhouse. The bit IDs are checked in `tests/test_buttons.py:7`.
- `test_each_attack_reaches_the_game` (`tests/test_facts_rom.py:73-76`) only shows that each button does some damage. A swap of L and R would still pass.
- **Suggestion:** add a damage-order test from the same range (LP < MP < HP, LK < MK < HK).

### N6 (low, unverified claim): Turbo speed and handicaps
- "Default three-star Turbo speed and equal handicaps" (`RULES.md:8`, `menus.py:8-9`) isn't checked by any RAM or screen test.
- Both seats get the same deterministic start state, so this isn't a fairness problem, but the rules make a claim nothing verifies.
- **Suggestion:** assert the speed and handicap bytes in `test_start_state_facts`, or commit a reviewer screenshot of that menu.

### N7 (low, the match might never end): no-winner games repeat without limit
- `match.py:204-213` replays a no-winner game with no cap in the finals. Two passive players could repeat roughly 14,900-frame no-winner games forever.
- **Suggestion:** a cap that pauses the match for the operator, or a note in the runbook.

### N8 (low, rules clarity): facing direction
- `RULES.md:184-185` says facing "follows from the x positions". In SF2, a fighter doesn't turn around while in the air or mid-attack (for example on a cross-up), so this is only usually true. Suggest saying "usually follows".

### N9 (docs and hygiene)
- `README.md:17` and `RUNBOOK.md:31` link `AGENTS.md`, which isn't in the snapshot.
- The "MK announcer voice" mentioned there is a production asset, not a player account.
- Some test names still say "mk" (`test_config.py:20`, `test_rules_docs.py:19`, `test_workspaces.py:34`), but the tests themselves are SF2-specific.
- `GameResult.rounds` lists a simultaneous credit as P1 then P2 (`game.py:96-97`). This is display order only; scoring doesn't use it.

## Checked and found sound (static review)

- **Same messages for both sides.** Both get the same `decide` message, facts and screenshot path; only `side` and `character` differ (`game.py:286-294`, `protocol.py:22-40`).
- **Timing.** Each side is timed from its own send to its own line feed on the monotonic clock, with a reader thread per player (`player.py:430-468`, `593-629`).
- **Late, broken and down handling.** Closing moments and voiding match RULES §6 (`game.py:326-397`).
- **Reply checks** match RULES §5 (`buttons.py:91-155`).
- **Seat and character swap.** Set 1 has Claude as P1/Ryu, set 2 has ChatGPT as P1/Ryu. The deciding game's coin flip uses the OS secure random source, is saved before the game, and is reused on replays. No-winner games get new IDs (`match.py:19-24`, `194-224`).
- **Isolation is SF2-only.** Users `sf2claude` and `sf2chatgpt`, group `sf2players`, `/etc/sudoers.d/sf2-players`, `~/.sf2-env`, `/Users/Shared/sf2-assets`, `/Users/Shared/sf2-shots` (`ops/setup-player-users.sh`).
  - Workspaces drop `run_as` and empty `shots` (`workspaces.py:33-56`).
  - The finals require two different non-operator users and a screenshot folder both can read (`match.py:50-114`).
  - Nothing references MK accounts or files.
- **PAL timing in the referee.** The tape metadata records `emu.fps` and the sample rate (`game.py:130`). The video's frame rate and audio come from the core. Audio rate rounding (`video.py:46`) is negligible.
- **Tied-timeout no-winner sequence** matches `docs/RAM.md:21-25` (`tests/test_facts_rom.py:49-56`, `tests/test_game.py:81-90`).

## Proposed `rules/SIGNOFF.md` text

**Now (must fix first):**
> Independent Claude audit of commit `73576c952dc5d2de1af72ea90b3c1906786c451b`: not signed off. The referee treats any fighter health of 0 as a knockout (`referee/facts.py:128,135`), while the ROM's knockout value is 255. If the ROM allows a fighter to stand on 0, the referee stops asking during a live round and decides it with no input. Either prove with a ROM test that 0 cannot occur while the round is live, or base the knockout on the 255 value and state it in RULES.md §3. Recommended before the finals: fix the live screen's 60 fps assumption, correct the "about 8 minutes" in RULES.md §6 to about 10 minutes at PAL, and add ROM tests for simultaneous round credits from 1-1 and for the order of attack strengths.

**After the fix (name the new commit, not this one):**
> Independent Claude audit of commit `<new hash>`: the rules and the referee are fair to both sides and match each other for SF2 Turbo (European v1.0 PAL, Ryu/Ken), including attack mappings, the knockout value, simultaneous round credits, no-winner games, seat swaps, the deciding game's coin flip, isolation and PAL replay timing. MK sign-offs do not carry over.
