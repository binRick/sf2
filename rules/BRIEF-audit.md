# Brief for the rules audit

You are auditing the rules and the referee of an AI-vs-AI Street Fighter II Turbo match before it is played. Two AI
players (Claude and ChatGPT, swapping seats between sets) will each build a player program that plays by `rules/RULES.md`. A referee
in `referee/` runs the game.

## The job

1. Read `rules/RULES.md` and the code in `referee/`.
2. Look for fairness problems and rule bugs. Anything that gives one side information, time, or a way to act
   that the other side does not get is a fairness problem. Anything where the code does something different from
   what RULES.md says is a rule bug. Check in particular: the two sides get the same messages, the timing and
   the late/broken/down handling, reply validation, what the facts show, the character and side swap between
   sets, isolation between the two workspaces, and whether RULES.md is clear and complete enough for a player
   to build against.
3. Do not change any files. Write a list of the problems you found, each with the file and line, why it matters
   and a suggested fix. If you found none, say so.
4. Propose sign-off text for `rules/SIGNOFF.md`: one short paragraph that says the rules and the referee are fair
   and match each other, or states exactly what must be fixed first.

## SF2-specific checks

Review the exact committed snapshot named in the audit request and include its full hash in your report.
The target is European v1.0 (PAL), default three-star Turbo and equal handicaps, with Ryu and Ken.
Check the six attack mappings, the measured RAM map and phase transitions, KO health sentinel,
simultaneous round credits after repeated draws, and no-winner bouts. Read docs/RAM.md and the ROM tests.
Check that bout scoring cannot prefer P1 simply because both counters changed on the same frame.
Check that replay timing and audio follow the core's PAL frame rate rather than an assumed sixty fps.
Check that isolated users, environment files, shared assets and screenshots are SF2-specific and do not
use or modify MK player accounts or files. Do not inspect built MK players.

Do not build a player during the audit. Your report must distinguish blocking findings from observations.
For each blocker give a reproducible path or test, relevant lines, and the smallest suggested fix.
Propose sign-off only for a commit you actually reviewed; never inherit the MK sign-offs.
