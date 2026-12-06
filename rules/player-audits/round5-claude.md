Original independent report. Paths refer to the retained local review snapshot; hashes identify its exact source. Later revisions supersede earlier approvals and blockers.

# Player compliance review, round 5 (current snapshot)

**Verdict: I'm approving the source for both players. I found no blockers.** Every substantive blocker from earlier rounds is fixed in this source, including all those in the round-3 and round-4 reports. The observations below are low severity, apart from one liveness check for ChatGPT that the final practice must cover. **Neither player has finals approval.** The final real practice and the freeze-hash recheck are still to come.

## Scope and limits
- **No shell in this session.** I had only read and search tools, so I could not recompute any SHA-256 or check on-disk file modes. The hashes below are the MANIFEST values. They agree, file by file, with the hashes each builder reported (`claude/PRACTICE-LOG.md:139-146`, `chatgpt/BUILD-REPORT.md:70-80`).
- `MODES.json` records both `run` files as 0755 (493) and both have valid shebangs. I have not confirmed the executable bit on disk.
- **"Reproduced" here means traced line by line, not executed.** I traced every case below through the code, including how Python's `json` and `asyncio` behave. I also checked that each builder's test expectations match the code: the ChatGPT 24-case matrix and the Claude parametrized counts add up to the reported 23 and 232.
- I ran no tests, games or model calls, and inspected **zero raw model-call transcripts and zero practice tapes**. Every live result mentioned here is operator- or builder-reported.

| Runtime file | MANIFEST SHA-256 | Changed since last review |
|---|---|---|
| claude/player.py | `24278fe3bbce1aa27c4d5c153d3c5a0c6f663462c81ebff72f7d0df37b9a569b` | yes (round 3 was `422d4e…`) |
| claude/prompt.md | `2b14c50c371637a3144cb1b05fa2877b32cdf53583287d9bc64430547ea9bec7` | no |
| claude/pngscale.py | `ce5dd0ac90157da9010321c21b830e6596143994ecd98601dcde7322333e810b` | no |
| claude/run | `bdc577eccbe3203fb53c0e084ee1f836c91baedc4249d922ff08f2e0aa71da8d` | no |
| chatgpt/player.py | `0441ffcbdddc010b77de39b5736386ad4aa514a75f9f4154ab0a210744681670` | yes (round 4 was `a05da2b2…`) |
| chatgpt/route.py | `ebf77234960597920848ac7b8937b4a3f4dc6dbae292c5050efca7492f26f991` | no |
| chatgpt/prompt.txt | `48697fcc3e9a682ce46c083021c96a5b5ab4dbe2ef0e082eda654e0e30e64d07` | no |
| chatgpt/reply.schema.json | `5e28ac6d21e018096b43d5727adaaeb4f7b335f76ca2c1d96822d715a8c173fc` | no |
| chatgpt/catalog.json | `4667a6de48d4c7b6ea1d4ab5b8e00b36aecb3fba24f16200d74d3dc5bff2b309` | no |
| chatgpt/run | `2aff5025034188e728cca3b856f000d45c2fe8e9d80c368a7b5f5795d6078758` | no |

---

## ChatGPT: earlier blockers rechecked

| Earlier blocker | Status | How I traced it on this source |
|---|---|---|
| R4-1: an explicit auth or rate-limit failure became a late decision | **Fixed** | `structured_causes` (`player.py:91-103`) now looks at `code`, `type` and every status field together. Unfamiliar values add no evidence. A `turn.failed` carrying `invalid_token` + `authentication_error` + 401 gives `{auth}`, so it signals `auth`. `rate_limit_error` + 429 gives `usage_limit`. |
| R4-2: a nonzero exit discarded a completed first answer, or turned it into a pause | **Fixed** | `have_answer = raw is not None and (completed or returncode == 0)` (`:290`). A completed turn with exit 1 and a `401 Unauthorized` stderr line forwards the 11-frame first answer as it is. Only a `turn.failed` overrides it (`:289`). |
| R3: duplicate `frames` keys picked the later plan | **Fixed** | `unique_fields` rejects duplicate keys at any depth, including escaped spellings (`:34-44`). The raw text is sent instead (`:308-311`). |
| R3: a known unrelated failure could still signal down | **Fixed** | A failed turn with an unrelated status or code returns no signal. Text and stderr are consulted only when the structured fields give no evidence (`:118-140`). A failed turn with HTTP 400 plus a stderr `401` gives no signal. |
| R3: a SIGTERM during cleanup was swallowed | **Fixed** | `finish()` absorbs cancellation until its future is done, then re-raises it (`:179-191`). `close_cli` runs in its own task and always awaits the shielded launch, then kills the process group (`:194-215`). A second cancellation can no longer skip the group kill. |
| R1: `NaN` turned an answer into silence | **Still fixed** | `parse_constant` rejects it, an overflow to infinity is caught at `compact` (`:23,299-311`), and the raw text is sent. |

**Other required points, confirmed:**
- The screenshot is verified before every call (signature, then decoded) and passed to the CLI as `--image` (`:223-237`).
- The model sees the fixed prompt plus the raw `hello`, its last two turns and the current message, with no derived text (`:234-235`).
- One call per decision, no retry.
- A model-written `error`, a wrong decision number or `decision: true` becomes a broken reply (`:301-306`).
- `bye` and every new message cancel the running call and kill its process group.
- The environment is an allowlist, ChatGPT login is forced, and tools are disabled (`route.py`).
- Model text never reaches the down classifier: it only looks at CLI failure records and stderr.

## Claude: earlier blockers rechecked

| Earlier blocker | Status | How I traced it on this source |
|---|---|---|
| R3: an explicit empty first answer could be replaced | **Fixed** | `answer_parts` counts every text block, even an empty one or one with a missing or non-string `text` (`player.py:652-674`). Two or more texts, or a result text that differs from the one text, are sent raw together and the referee counts that as broken (`:627-633`). |
| R3: a local size limit could signal `usage_limit` | **Fixed** | Text only matches the CLI's own account-limit names, and must match a whole line (`:109-129`). "You've hit your file size limit" and "…upload size limit" match nothing, so they give a plain error. |
| R3: backticks inside `say` broke a valid move | **Fixed** | The whole text is parsed as bare JSON first. An outer fence is removed only if the bare parse fails and the fence wraps the entire text (`:273-288`). |
| R3 obs: a rejected `rate_limit_event` beat an unrelated error | **Fixed** | Unrelated codes and statuses are now checked before the event (`:732-735`). |
| R2: two plans, `NaN`, joined texts, pre-init 429, SIGTERM during launch | **Still fixed** | `strict_loads` (`:251-258`). Failure classified before init (`:567-577,591-595`). Self-pipe waker plus `cancel_all_calls` waiting on the per-call lock (`:461-504,886-974`). |
| R1: retry, direction label, screenshot, identity, environment, resume | **Still fixed** | One call (`:856`). Fixed facts template with signed `dx` (`:357-380`). No call without a readable PNG (`:438-442`). Identity is enforced (`:677-699`). Environment allowlist (`:75-84`). Resume filter runs only when the attempt changes (`:761-776`). |

---

## Observations (not blockers)

**ChatGPT**
1. **Liveness, still unverified live (the most important item).** The first agent message without a `commentary` marker is taken as the answer (`:262-269`). If Codex sends an unmarked preamble message first, every decision becomes broken. That is compliant but would stop play. No genuine call has run on this hash.
2. **The CLI's failure text never reaches the log.** On a failure only `exit=` is reported (`:271`), and the CLI's failure messages and stderr are discarded. A real auth problem that isn't classified is invisible to the operator. Suggested fix: write the failure messages and stderr lines to stderr.
3. **The player can stay silent on a real auth failure.**
   - Upstream Codex releases I know of word refresh failures as "Your access token could not be refreshed because…". That doesn't match the anchored pattern at `:65-66`. I can't confirm the installed CLI's wording from this snapshot.
   - Conflicting structured fields also give silence, for example the OpenAI style `invalid_request_error` plus 401. Codex's `turn.failed` normally carries only `message`, so this is out of schema.
   - The result is a late decision, never a move. The rules make the down signal optional ("may"), so this is hardening, not a breach.
4. **By design, a `turn.failed` overrides an answer already received.** It withholds the answer and may send a down signal (`:289-298`). Similarly, with no terminal event, a nonzero exit and a stderr auth line, it signals down. Both act on CLI-reported failures, not on the position. Neither case should arise with tools off, since there is one sampling request per turn.
5. **Cleanup could block.** The pipe drain after the group kill has no time limit (`:201`). It would hang only if a descendant escaped the process group and held a pipe open; `--no-daemon` makes that unlikely.
6. **Carried from earlier rounds.**
   - SIGHUP is not handled.
   - Model identity is checked only if an event reports a model.
   - `tools=[]` was shown with a loopback request inspector, not on the real route. `route.py` and `catalog.json` are unchanged since that probe.
   - A malformed referee line (a non-object, or no `type`) would crash the player. The referee never sends one.

**Claude**
1. **Model text could reach the down classifier in one narrow case.** If an API-error assistant message is followed by a successful, non-error result, the result text (the model's answer) is matched against diagnostic lines (`:610-618`). It would also need to be exactly a whole-line account diagnostic. This flow is outside the CLI's normal stream. Suggested hardening: include `result` text only when `_is_failure(result)`.
2. **A rejected `rate_limit_event` can still signal `usage_limit` on its own.** It applies only when a failure has no structured cause, such as the `unknown` error enum (`:734-735`). That can be wrong for an account running on overage, but the CLI did report the rejection.
3. **Extra keys are dropped from a usable answer** (`:305`), including a model-written `decision` or `error`. Claude plays that answer, whereas ChatGPT sends it as broken. Buttons and `say` are unchanged, so this counts as format conversion. The asymmetry is noted for the operator; ChatGPT's schema makes extra keys impossible anyway.
4. **Robustness only.**
   - `_signed` raises on a float fact (`:350`).
   - The PNG scaler's `IndexError` and `struct.error` are not caught (`:429`), so a malformed PNG with a valid signature would make the decision late.
   - The referee sends integers and valid PNGs, so neither should occur.
5. **Deployment items.**
   - `~/.sf2-env` (`run:6-8`).
   - The unpinned fallback binary `/Users/Shared/sf2-assets/bin/claude` (`:57`).
   - Whether any `CLAUDE.md` or memory file reaches the context despite `--setting-sources ""`. Any such text would be fixed text, but it is outside this review.
6. **Reporting.** `PRACTICE-LOG.md:155` still has no per-game table (§8 reporting).

## Required deployment verification (not source blockers)
1. **Freeze check.** Recompute every manifest hash. Confirm both `run` files are 0755 and executable under `sf2claude` and `sf2chatgpt`.
2. **One full real practice per player on these exact hashes, covering P1/Ryu and P2/Ken.**
   - **ChatGPT:** valid replies, not `raw` broken ones (observation 1). No `Ambiguous CLI event` or `CLI session` lines. Either a real-route tool-list check, or the operator explicitly accepts the loopback evidence.
   - **Claude:** `CLI init verified` in stderr, `CALLS=1` on every decision, and no `identity check failed`, `answer check failed` or `several answer texts` lines.
3. **No CLI process left for either account after `bye`.** The referee's pre-start check already covers this.
4. **Update both practice reports** after the final practice.

## Evidence boundary
- **Claude:** the builder reports **232 passing tests** and **one genuine decision on this hash**: init, model, empty tools, subscription and fast mode off all verified, a 12-frame reply in **2.56 seconds**, and a clean exit on `bye`. The earlier 193-decision win against `random:7` was on older source.
- **ChatGPT:** the builder reports **23 passing tests** (the 24-case matrix counts as one) and **no genuine call on these hashes**. The 6.071-second decision and the 105- and 79-decision wins against idle were on earlier source.
- **Shared setup:** the referee's 384 Python and 14 screen tests, plus isolation and doctor checks, are operator-reported.
- **What this approval covers:** the source hashes above, on static review only. Any change to a file voids the approval for that file.