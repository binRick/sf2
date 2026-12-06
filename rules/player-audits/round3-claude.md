Original independent report. Paths refer to the retained local review snapshot; hashes identify its exact source. Later revisions supersede earlier approvals and blockers.

I found **no source blockers in either player**. Source approval is justified for both on static review of the hashes below. **Neither player has finals approval.** Several new strictness checks in both have not yet been exercised in a real game.

## Scope and limits
- **What I did:** read every file in the snapshot, including all four prior reviews. I changed nothing, ran nothing and made no model calls. I inspected **no real model-call transcripts and no practice tapes**, so every live result below is operator-reported.
- **No shell.** I had only read and search tools, so I couldn't recompute SHA-256 hashes or check file modes on disk. The hashes below are the MANIFEST values.
  - `BUILD-REPORT.md:42-48` gives the same hashes for all seven ChatGPT files, but the freeze check still needs to recompute them.
  - `MODES.json:8,26` records both `run` files as 0755, and both have valid shebangs. The executable bit on disk is unchecked.
- **"Reproduced" means traced, not executed.** I followed each substantive case line by line, including how Python's `json` and `asyncio` behave. I did not run them.

| Runtime file | SHA-256 (MANIFEST) | Changed since round 2 |
|---|---|---|
| claude/player.py | `422d4ecbb3f6fe3a3010df09a5e55bea163368570b50322bc4b61678e764d032` | yes |
| claude/prompt.md | `2b14c50c371637a3144cb1b05fa2877b32cdf53583287d9bc64430547ea9bec7` | no |
| claude/pngscale.py | `ce5dd0ac90157da9010321c21b830e6596143994ecd98601dcde7322333e810b` | no |
| claude/run | `bdc577eccbe3203fb53c0e084ee1f836c91baedc4249d922ff08f2e0aa71da8d` | no |
| chatgpt/player.py | `6013a1a2cad038ec8ce6064703ffb84e022c62288d87fe2f62d73cff8cf0414b` | yes |
| chatgpt/route.py | `ebf77234960597920848ac7b8937b4a3f4dc6dbae292c5050efca7492f26f991` | no |
| chatgpt/prompt.txt | `48697fcc3e9a682ce46c083021c96a5b5ab4dbe2ef0e082eda654e0e30e64d07` | no |
| chatgpt/reply.schema.json | `5e28ac6d21e018096b43d5727adaaeb4f7b335f76ca2c1d96822d715a8c173fc` | no |
| chatgpt/catalog.json | `4667a6de48d4c7b6ea1d4ab5b8e00b36aecb3fba24f16200d74d3dc5bff2b309` | no |
| chatgpt/run | `2aff5025034188e728cca3b856f000d45c2fe8e9d80c368a7b5f5795d6078758` | no |

---

## Claude: round-2 findings rechecked

| Round-2 finding | Status | Evidence on this source |
|---|---|---|
| Two plans in one answer (11 frames, then a fenced 12) produced a usable reply | **Fixed** | The whole answer must be one strict JSON value, with at most one fence around all of it (`player.py:246-268`). No search for an object inside prose. Two fences means the count isn't 2, so it fails at `:257`. The raw text goes out as `model_text` (`:281-282`). |
| `NaN` in an extra field was accepted | **Fixed** | `strict_loads` rejects NaN/Infinity, numbers that overflow to infinity, duplicate keys at any level and too-deep nesting (`:218-243`). The error classes propagate out of the C JSON scanner, and are caught at `:267`. |
| Several answer texts | **Fixed** | Two or more text blocks, or a result text that differs from the single text block, are sent together as raw text, which the referee counts as broken (`:597-603`). |
| `invalid_request` plus "output token limit" text gave `usage_limit` | **Fixed** | A known unrelated structured error is final (`:672-673`). Separately, the regex excludes token, output and context limits (`:102,115-116`). |
| Structured 429 before the CLI's init message went to the identity-mismatch branch | **Fixed** | A failed result is kept even before init (`:568-572`). An API-error assistant message counts before init too (`:545-555`). Both go to the classifier (`:584-593`), so a 429 gives `usage_limit`. A success result or ordinary assistant message before init is still an identity failure (`:556-557,569-570`). |
| SIGTERM during launch could miss the CLI | **Fixed** | The handler only writes a byte to a self-pipe (`:834-840`). The main loop then shuts down (`:885-888,910-912`). `cancel_all_calls` sets a closing flag under the registry lock, so no new CLI starts (`:441-452,477-480`). `cancel()` takes the per-call lock that `Popen` holds, so it waits for the process handle and then kills the whole group (`:465-473,493-501`). Every window (before registration, during `Popen`, after) ends in the call being cancelled or killed. |

**Other required points, rechecked independently:**
- **One model call per decision, no retries** (`:794`). Buttons are passed through unchanged (`:284-285`).
- **Screenshot required:** no readable PNG means no model call and no reply (`:418-422,783-789`). The image is only scaled up by nearest neighbour; on a scaler error the original bytes are sent (`pngscale.py:109-118`, `player.py:405-411`).
- **Facts:** one fixed template with signed `dx` and `|dx|` as numbers (`:337-360`). No prose is picked from values. History holds only the player's own past facts and replies (`:363-381`).
- **Identity:**
  - The init message must name `claude-opus-5-5`, with an explicit empty tool list, no MCP servers, no API key and fast mode off (`:621-633`).
  - Every assistant message must come from that model (`:558-559`), and the result's model usage must list only that model (`:636-643`).
  - Any mismatch means nothing is sent (`:573-575,594-596`).
- **Environment:** the CLI gets an allowlisted environment only (`:72-81`).
- **Resume:** history is in memory only and filtered when the attempt changes (`:699-714`). Answers from an older attempt are not recorded (`:742`).
- **No answer reused:** a reply goes out only if it belongs to the current decision and was not cancelled (`:733-738`).
- **Stdout:** stdout is a private copy of fd 1; fd 1 itself is pointed at stderr (`:129-133`).

**Claude observations (not blockers)**
1. **The new strict rules have run live only once.** The operator reports one real decision on this source. A full game must show:
   - `CLI init verified` in stderr;
   - no `CLI identity check failed` lines;
   - no `several answer texts` lines;
   - `CALLS=1` on every decision.

   If the CLI splits text blocks or adds a helper model to its usage report, answers are rejected as late. That is compliant, but it would stop play after 10 failures.
2. **A rejected rate-limit event beats an unrelated error.** A `rate_limit_event` with status `rejected` adds a limit code (`:564-567`), and limit codes are checked before unrelated ones (`:668-673`). An account running on extra usage that then hits, say, a 500 error would signal `usage_limit`. It is a real CLI report, but a narrow false down. Suggested fix: ignore that event when an unrelated structured error is also present.
3. **Extra keys are dropped from a usable answer** (`:285`), including an `error` key the model writes. ChatGPT sends such an answer as broken. Buttons are unchanged either way.
4. **Deployment items:**
   - `run:6-8` loads `~/.sf2-env`, and `PATH` or the fallback path (`:54,489`) decides which `claude` binary runs.
   - Whether the CLI loads any `CLAUDE.md` with `--setting-sources ""` is unverified. Any such text would be fixed, but it is outside this review.
5. **Robustness only:** `_signed` uses the `+d` format (`:329-330`), so a facts value that is a float would raise an error and leave the decision unanswered. The referee sends integers.
6. **`PRACTICE-LOG.md:82-89` has no per-game table and no source hash yet.** It needs these after the final practice (§8 reporting).

---

## ChatGPT: round-2 findings rechecked

| Round-2 finding | Status | Evidence on this source |
|---|---|---|
| A later answer overwrote the first | **Fixed** | The first completed agent message that isn't marked commentary is kept, even if it is empty or malformed (`player.py:117-137`). Later messages can't replace it. Skipping commentary follows the CLI's own marker, not the content. |
| Misclassification in both directions | **Fixed** | Stdout and stderr lines are parsed defensively (`:46-51`). Structured codes and statuses are checked before text (`:56-70`). Text must match an exact login or limit phrase at the start of the message, followed by its end or `.`/`:` (`:74-79`). So "failed to parse usage limit configuration" gives no down signal, and a non-JSON stdout line no longer hides a stderr `401 Unauthorized`. |
| NaN and nonfinite numbers | **Still fixed** | `:155` rejects them on parsing; `:160-164` catches overflow to infinity when the reply is serialized. The raw text is sent. |
| CLI process groups killed | **Still fixed, launch race covered** | `asyncio.shield` keeps the launch handle even if cancellation arrives mid-launch. The `finally` block waits for the launch and kills the group (`:83-101`). |

**Other required points:**
- Fixed prompt plus the raw `hello`, the last two turns and the current message, unaltered (`:107-108`). The screenshot is attached with `--image` (`:109`).
- One call per decision, no retries. A model-written `error` key is sent as broken (`:156-159`).
- Route: ChatGPT login is forced, the model and low effort are pinned, and the environment allowlist excludes `OPENAI_API_KEY` (`route.py:19-38`).
- Tools are switched off by feature flags and the catalog (`route.py:8-16,25-28`, `catalog.json:34,56,67`).
- History is in memory only. Any new message, including `bye`, cancels the running call (`:195`).

**ChatGPT observations (not blockers)**
1. **This source has had no live call.** `BUILD-REPORT.md:3,24` says its one real decision check was refused by approval, and the 105-decision and 79-decision games ran on earlier sources. The new event handling needs real evidence:
   - If Codex sends an unmarked preamble message first, every decision becomes broken. That is compliant but stops play.
   - The final practice must show valid replies, and no `CLI session reported a different model`.
2. **The model check almost never fires** (`:124-127`). It acts only if an event carries a `model` field, which Codex's start events normally don't. Identity rests on `-m` and the provider settings, which §7 allows.
3. **The tool list was checked against a local request inspector, not the real ChatGPT route** (`check_tools.py:28-32`). `route.py` and `catalog.json` are unchanged since that probe ran. Tools that appear only with a ChatGPT login remain unverified.
4. **No screenshot pre-check** (`:109`). If the PNG can't be read, whether Codex fails the call or answers without the image is unverified. Suggested fix: check that the file exists and starts with the PNG signature before launching, as Claude does.
5. **Duplicate keys: the last one wins** (`:155`). This is exactly what the referee would do with the same raw text, so nothing is repaired. Strict schema output should prevent it anyway.
6. **An unrelated structured code doesn't stop the text check** (`:54-80`). The phrases are all unambiguous login or limit messages, so the risk is low.
7. **Narrow signal gaps:**
   - A SIGTERM that arrives while the loop is awaiting `stop_task` is swallowed (`:173-176`); the active call is still killed.
   - SIGHUP is not handled (`:187`).
   - A second cancellation during `await launch` (`:94`) skips the group kill; the asyncio transport still kills the direct process.

   The referee's account-wide cleanup covers what is left in all three cases.
8. **An answer is withheld if the CLI exits non-zero after answering** (`:143`). The decision counts as late, not broken. That is not a repair.
9. **The test count doesn't match the operator note.** `test_player.py` has **10** test methods and `BUILD-REPORT.md:17` says 10 passed; the operator note says nine.

---

## Required deployment verification (not source blockers)
1. **Freeze check:** recompute every manifest hash and both `run` modes (0755), executable under the dedicated accounts.
2. **One full real practice per player on these exact hashes, covering P1/Ryu and P2/Ken.**
   - Claude: the checks in observation 1.
   - ChatGPT: the checks in observation 1, plus one decision showing the tool list on the real ChatGPT route, or the operator explicitly accepts the local-inspector evidence.
3. **After `bye`, no CLI process is left** for either account. The referee's pre-start check already covers this.
4. **Deployment items:** `~/.sf2-env`, the binaries on `PATH`, `/Users/Shared/sf2-assets/bin/claude`, and `CODEX_HOME`.

The operator's note mixes round-2 and round-3 statements ("56 tests", "running a corrected real practice"). `PRACTICE-LOG.md:85-87` says that run was interrupted and is not counted, so I've treated it as superseded. I have counted no practice as completed on either current source.

## Decision
- **Claude: source approved** on static review of the hashes above.
- **ChatGPT: source approved** on static review of the hashes above. Observation 4 (screenshot pre-check) is the most worthwhile hardening.
- **Neither has finals approval** until the deployment checks pass. Any hash change voids the approval for the changed files and needs a fresh review.