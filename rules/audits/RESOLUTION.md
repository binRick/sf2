# First audit findings and corrections

Both independent reviewers audited commit `73576c952dc5d2de1af72ea90b3c1906786c451b` and withheld sign-off.
Their complete reports are recorded beside this file. Corrections require a second independent review.

- Exact-zero health: reproduced on the pinned ROM in both seats with controlled test WRAM. A zero-health
  fighter can move while round state remains live. Phase detection now distinguishes the raw KO sentinel
  from public health normalization; zero remains playable. Natural KO/draw paths and attack strengths have
  additional ROM checks. No match state is modified by these tests.
- Deadline/EOF race: the most recent dispatch/deadline remain available until the next request. Settlement
  waits for an already-expired ask to finish its bounded reader/exit diagnostic work, rather than letting
  a short answer timeout cut adjudication off. Two real-process regressions cover post-deadline stdout closure
  while the process stays alive, once in each seat. Timely inputs stand and the pause follows their frames.
- Screenshot isolation: finals reject containment in either direction, resolve symlinks, and check both
  read access and inability to write every existing screenshot path component. The effective game directory
  is checked before each game. A general screenshot-path guard also refuses overlap with the private tape.
- Account cleanup: entrants are bound to sf2claude/sf2chatgpt, including which entrant owns each identity.
  Account-wide cleanup refuses every other user even in practice. Regression tests prove refusal before cleanup.
- Workspace reproducibility: the audit export accidentally omitted the tracked `players/*/.gitkeep` files
  and AGENTS.md. Both seed folders actually exist in the reviewed Git commit and the real workspace command
  succeeded for both sides. New snapshots include every tracked file. Workspace creation additionally supports
  absent seed folders, and a regression creates both workspaces from a source without any players directory.
- Training isolation: the runbook now provisions dedicated SF2 accounts before handing over build workspaces.
  Actual player sessions remain pending that OS setup; the prepared operator-side copies contain no player code.
- PAL broadcast timing: the game runner passes the core fps and decision length into the live publisher;
  fps travels in screen state and drives both browser pacing and its clock. Replay encoding already used the core
  rate. A real publisher/ROM test and a headless live-page test cover the complete path.
- Rules: clarify zero health, tied credits, delayed facing, dedicated account names, screenshot access,
  and the roughly ten-minute frame cap. Replace the inherited spear example. Winnerless bouts can repeat
  without a numerical cap under the published format; the runbook documents operator pause.

The first audit snapshot contained 71 source/document files. This packaging omission did not alter the reviewed
rules or referee bytes, but limited conclusions about empty seed folders. No MK player source was exposed.

## Second review

Claude signed off the source at `2b42f17` (static review). ChatGPT closed every original blocker but
reproduced two additional races and withheld sign-off; unanimous approval has not yet been obtained.
The full Python suite on `2b42f17` passed all 354 tests on mini, including ROM and video checks.

Corrections staged for the next review:

- Exit observation records the down timestamp immediately, but the exit watcher waits for reader chunks
  already received through that time before resolving a pending answer as unanswered. A failed stdin write
  follows the same settlement path. Real-process, delayed-reader regressions cover both exiting seats.
- A completed decision that reaches the failure-streak limit also records every already-observed disconnect.
  A regression combines one seat's tenth failure with the opponent's post-deadline stdout closure, runs the
  twelve frames, and reconstructs resume to verify that both failure streaks restart at zero, in either seat.
- Missing a deadline remains `late` in the completed decision and screen statistics, with a later disconnect
  recorded separately as the pause reason.
- Nonblocking observations: exact per-button damage checks catch swapped punches/kicks; KO/draw paths include
  both leading seats; the rules distinguish the observed trailing-only draw credit; mid-match screenshot
  validation errors produce a clean refusal instead of a traceback.
