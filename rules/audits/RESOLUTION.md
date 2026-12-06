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

## Third review

Claude again signed off the source at `581e6b4` (static review). ChatGPT withheld sign-off after reproducing
three further callback-order/boundary cases, while confirming the missed-deadline classification fix.
The complete Python suite on `581e6b4` passed all 361 tests on mini.

Corrections staged for the next review:

- Down observations retain the minimum timestamp and the cause associated with it, regardless of whether an
  exit callback or an earlier queued EOF is processed first. Diagnostic exit codes do not erase that cause.
  A regression reverses callback order and seat order around an EOF preceding the other seat's reply.
- Reader catch-up has no wall-clock cutoff. It waits for the finite classification of the bounded chunk
  already received through the cutoff time. Delayed-reader regressions now hold parsing beyond five seconds
  in both seats; a referee-side scheduling delay cannot convert a timely reply into a forfeit.
- Pause/scoring disconnect checks drain each reader's observations and rescan after awaiting diagnostic reasons.
  The combined tenth-failure regression now also closes real stdout on frame six, verifies EOF is queued before
  frame seven, completes all twelve frames, and reconstructs resume with both counters reset, in either seat.
- Clean configuration refusals catch dedicated exception types; unrelated ValueError bugs retain tracebacks.

Known nonblocking display limitation: the live fight-time clock currently restarts after a resume, while the
replayed video retains cumulative game time. Input tapes, scoring and playback rate are unaffected. This is
recorded for a later broadcast-only correction rather than changing game metadata during the timing audit.

## Fourth review

Both reviewers withheld sign-off on `c95e962`. The complete Python suite on that commit passed all 370 tests
on mini, while the independent reviewers reproduced additional transport-boundary cases.

Corrections staged for the next review:

- Real EOF is stamped and published atomically in the reader inbox immediately on the empty read, before
  closing the descriptor. A real-pipe regression deliberately holds descriptor cleanup while the other
  seat replies; the earlier EOF still voids the decision, with either seat disconnected.
- Settlement waits for the actual first eligible reply instead of guessing that its coroutine will finish
  within five event-loop turns. Timeout catch-up stops once that first reply is ready, without waiting for
  an irrelevant duplicate line that arrived later. A mirrored real-process regression holds duplicate-line
  classification across the deadline while both timely first replies remain valid.
- A voided decision rescans physical disconnects and explicit down signals while gathering diagnostic reasons,
  so a second down during that grace period is included in the pause, in both seat orderings.
- The final pause snapshot records a monotonic observed_at boundary and drains all observations through it
  before writing the down-player list. Later cleanup shutdowns are not new pause causes. Process status checked
  by sync is recorded as an observation immediately. The snapshot boundary is documented in the shared rules.


Round five: Claude approved with low-severity caveats; ChatGPT withheld approval for explicit down signals lost during pause settlement and missing resume boundary on frame-cap pauses. Follow-up settles eligible first answers before cancelling asks and always records the resume decision when a pause names a down seat. Verification pending.

Round six: Claude signed off; ChatGPT withheld approval for different settlement and recorded pause cutoffs. Follow-up carries the final cutoff into the pause record and filters completed answers and physical downs by that same boundary. Full suite on the prior source: 380 passed on mini; two later classification regressions passed separately.

Round seven: both independent auditors approve `6859eb70c60bcb562c6a5e70ac47c379396c8a23`. Reports and scope are recorded in SIGNOFF.md. The remaining private-tape diagnostic inconsistency is low severity and does not affect down seats or resume streaks.
