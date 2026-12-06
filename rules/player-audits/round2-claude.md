Original independent report. Paths refer to the retained local review snapshot; hashes identify its exact source. Later revisions supersede earlier approvals and blockers.

I found **no source blockers in either player**. Source approval is justified for both on static review of the hashes below. Neither player has finals approval. Claude's corrected practice is still pending, and ChatGPT's tool list on the real ChatGPT route has not been verified.

## Scope and limits
- I read every file in the snapshot. I changed nothing, ran nothing and made no model calls. I inspected no real model calls and no practice tapes, so every live result below is operator-reported.
- I had no shell, so I could not recompute SHA-256 hashes or check file modes on disk. The hashes below are the MANIFEST values.
  - `MODES.json:8,26` records mode 493 (0755) for both `run` files, and both have valid shebangs. I could not confirm the executable bit on disk; the freeze check needs to do that.
  - As a cross-check, the hashes ChatGPT's own report gives for `player.py`, `test_player.py` and `run` (`BUILD-REPORT.md:30-32`) match the manifest.

| Runtime file | SHA-256 (from MANIFEST) |
|---|---|
| claude/player.py | `ee081b6d6e49edddc6b0d49ad47a8ea050e0c145827aaa7ae2be57cf3f818c7a` |
| claude/prompt.md | `2b14c50c371637a3144cb1b05fa2877b32cdf53583287d9bc64430547ea9bec7` |
| claude/pngscale.py | `ce5dd0ac90157da9010321c21b830e6596143994ecd98601dcde7322333e810b` |
| claude/run | `bdc577eccbe3203fb53c0e084ee1f836c91baedc4249d922ff08f2e0aa71da8d` |
| chatgpt/player.py | `11a8e6367d2858688d868a384d773d01c83243c8e3e02b84c725ea0c0899dfed` |
| chatgpt/route.py | `ebf77234960597920848ac7b8937b4a3f4dc6dbae292c5050efca7492f26f991` |
| chatgpt/prompt.txt | `48697fcc3e9a682ce46c083021c96a5b5ab4dbe2ef0e082eda654e0e30e64d07` |
| chatgpt/reply.schema.json | `5e28ac6d21e018096b43d5727adaaeb4f7b335f76ca2c1d96822d715a8c173fc` |
| chatgpt/catalog.json | `4667a6de48d4c7b6ea1d4ab5b8e00b36aecb3fba24f16200d74d3dc5bff2b309` |
| chatgpt/run | `2aff5025034188e728cca3b856f000d45c2fe8e9d80c368a7b5f5795d6078758` |

---

## Claude: prior findings rechecked

| Prior finding | Status | Evidence |
|---|---|---|
| A broken answer triggered a retry | **Fixed** | There is one `ModelCall` per decision (`players/claude/player.py:688-692`) and no retry path. A broken answer is sent with the model's own `frames`/`say`, or its raw text (`214-230`, `707-716`). The test expects one call and the 11 frames unchanged (`tests/test_player.py:178-189`). |
| "to your right/left" label | **Fixed** | One fixed template with signed `dx` and `|dx|` (`player.py:287`); covered by `tests:380-389`. |
| Down classifier too broad | **Fixed** | Structured statuses and error codes are checked first (`560-575`). Otherwise a whole stripped line must fully match an exact CLI message (`91-107`, `576-580`). Anything else is a plain failure and no reply is sent. "14290" no longer counts as 429 (`tests:297-305`). |
| Whole environment passed to the CLI | **Fixed in source** | The CLI environment is built from an allowlist (`67-76`), and the CLI must report `apiKeySource` none (`539-540`). What remains: `run:6-8` still loads `~/.sf2-env`, and `PATH` decides which `claude` runs (`416`, fallback `49`). These are deployment items, and the operator reports them done. |
| Decision could go ahead without its screenshot | **Fixed** | No current PNG means no model call and no reply (`355-359`, `683-687`). |
| Wrong model or tools only produced a warning | **Fixed: now rejects the answer** | The CLI's startup message must show the right model, an empty tool list, no MCP servers, no API key and fast mode off (`531-543`). Each assistant message is checked for the model (`478-479`), and the final model usage must list only that model (`546-553`). Any mismatch sends nothing (`489-491`, `509-511`). |
| Resume filter ran on every decision | **Fixed** | It now runs only when the attempt number changes (`601-616`); covered by `tests:398-429`. |
| SIGTERM left the CLI running | **Fixed** | A signal handler kills the CLI process groups (`719-740`), tested at `tests:469-478`. `bye` and end of input also cancel (`649-654`, `751-754`, `769-772`). |

No situation-selected prose remains. The prompt is fixed. History contains only the player's own facts and replies, written as run-length button lists. The image is only scaled up by nearest neighbour (`pngscale.py:109-118`). Seat and character are taken from each message. Nothing is imported from `dev/` at runtime.

**Claude observations (not blockers)**
1. **The strict identity check has never run against the real CLI on this source.** The 193-decision game and the stopped self-play used the previous `player.py`.
   - If the real CLI reports the model name with a suffix, or lists a helper model in its usage, every answer will be rejected. That means 10 late answers in a row, the player is down and the match pauses.
   - That is compliant, but it would stop play. The corrected practice must show valid replies and the "CLI init verified" line in stderr (`player.py:526`). The test at `tests:259-264` is a fixture, not evidence.
2. **Effort is set only by `--effort low`** (`51`). The CLI's startup message doesn't report effort, so only a live call can confirm it.
3. **Small SIGTERM race.** The call is registered (`406-407`) before `self.proc` is set (`424`).
   - A SIGTERM in that window misses the new CLI, which runs in its own session.
   - The damage is limited: the CLI exits on its own within seconds, and the referee kills every process of the account before the next start.
4. **History wording depends on the player's own check** (`309-314`). It says "could not be used, so no buttons ran" based on the player's local check of its own reply, not on the game. That is allowed, but a reply the referee judged late is still shown as sent.
5. **An extra `error` key is dropped from a usable answer.** If the model returns a usable object that also has an `error` key, it is sent as a move with that key removed (`221-222`). ChatGPT sends the same answer as broken. Buttons are unchanged either way; the operator may want both handled the same way.
6. **`PRACTICE-LOG.md:7-14` is out of date.** It doesn't give a source hash, the stopped self-play or the corrected practice. Update it before freeze (§8 reporting).

---

## ChatGPT: prior findings rechecked

| Prior finding | Status | Evidence |
|---|---|---|
| A `NaN` answer produced silence | **Fixed** | Parsing rejects `NaN`/`Infinity` (`players/chatgpt/player.py:21-22,102`). Strict serialization is inside the `try`, so a value like `1e999` (which Python reads as infinity) also falls back (`107`); `RecursionError` is caught (`108`). The raw text is sent as a broken reply (`110-112`). Tests: `test_player.py:126-149`. |
| Only the launcher was killed, not its children | **Fixed** | Each call gets its own session (`53`). The whole process group is killed in `finally`, including when cancellation races startup (`55-67`). Tests cover the launcher and its child (`test_player.py:151-183`). |
| Run file modes | **Recorded as 0755** | `MODES.json:26`; not checked on disk. |
| CLI stdout parse not guarded (`86`) | **Not changed** | Observation 4 below. |
| No model identity check; tool probe uses a local fake provider | **Not changed** | Observations 1 and 2 below. |
| `unavailable` covers local failures (`40-45`), leftover `web_search_tool_type` (`catalog.json:57`) | **Not changed** | Web search is still turned off by `route.py:26`. |
| Output schema | **Not changed** | It constrains what the model writes; nothing is repaired afterwards. This is an operator policy point, not a violation. |

**What the source does:**
- **Prompt:** the fixed prompt plus the raw `hello`, the last 2 turns and the current message as JSON (`74`). No derived facts.
- **Screenshot:** always attached with `--image` (`75`).
- **Buttons:** passed through unchanged (`103-104`). A model answer containing `error` is sent as broken (`105-106`), so the model can't fake a down signal.
- **Calls:** one call per decision, no retries. A down signal is sent only after a failed call (`94-100`).
- **Cancellation:** any new message, including `bye`, cancels the running call (`142-145`). SIGTERM and SIGINT cancel the main task, which then stops the active call (`134-135`, `151-153`).
- **Subscription route:** the environment is an allowlist without `OPENAI_API_KEY`, and the command forces ChatGPT login, the model and low effort (`route.py:19-38`).
- **Tools:** switched off by feature flags and the local model catalog (`route.py:8-16`, `catalog.json:34,56,67`).
- **Resume:** history is in memory only, at most 2 turns (`138`).

**ChatGPT observations (not blockers)**
1. **Tool list on the real route is unverified.** `check_tools.py:28-32` sends the request to a local provider with `requires_openai_auth=false`. It cannot show tools that only appear with a ChatGPT login.
   - The source does switch tools off in the CLI, which §7 requires, so I accept the source.
   - Suggested hardening: reject the answer if the `--json` stream contains any item other than an agent message or reasoning (`85-91`).
2. **No identity check.** Nothing checks which model actually answered; this rests on `-m` and the provider settings.
3. **The down classifier matches substrings** across all failure messages and the whole of stderr (`29-46`, `95-97`).
   - The phrases are multi-word, so there is no "14290" problem.
   - But a stray stderr warning on an unrelated failure could still signal down, and `unavailable` covers DNS, connection and local startup failures.
   - Prefer structured error codes, and match only the final failure event.
4. **Unguarded `json.loads(line)` / `event["type"]` (`86-90`).** A non-JSON stdout line would turn a real usage limit into a late answer instead of a down signal. It is not disguised as a move, but it should be wrapped.
5. **The last agent message wins** (`88-89`). If Codex sends two in one turn, code picks one. Consider sending a broken reply when there is more than one.
6. **No screenshot pre-check.** If the PNG can't be read, what happens depends on how Codex handles `--image` (fail, or answer without the image). Unverified. Suggest checking the PNG exists and reading its signature before the call.
7. **SIGTERM can be swallowed.** If SIGTERM arrives while the main loop is awaiting `stop_task` (`142`), the cancellation is caught at `122-123` and the player keeps running until `bye` or end of input. The active call is still killed. No test covers SIGTERM.
8. **The build report is out of date.** `BUILD-REPORT.md:3,23` still says live validation is pending. It should record the 105-decision game on the corrected source, its seat and hash, and that the 79-decision game was the earlier source playing P2/Ken (`:42`).

---

## Live behaviour (operator-reported, not verified here)
- **Claude:** the corrected practice is pending. The 193-decision game and the stopped self-play ran on the earlier source, and the "every decision used its first answer, zero retries" claim can't be checked from this snapshot. The code handles either seat, but P2/Ken has not been played on the corrected source.
- **ChatGPT:** the corrected source won 2-0 as P1/Ryu over 105 decisions; the earlier source played P2/Ken over 79. So each seat has been played, but on two different sources. The tool list on the real route remains unverified.
- **Both:** hashes and modes must be rechecked at freeze. `~/.sf2-env`, the CLI binaries and account isolation are deployment items the operator reports done.

## Decision
- **Claude: source approved** on static review of the hashes above. The corrected practice must show the strict identity check passing against the real CLI, with valid replies and "CLI init verified" in stderr. If that check rejects answers, any fix needs a fresh review. `PRACTICE-LOG.md` also needs updating.
- **ChatGPT: source approved** on static review. The build report needs updating, and the operator needs to accept or verify the tool list on the real route. The suggested hardenings are optional, and any code change needs a fresh review.
- **Neither has finals approval.** Any hash change after the current Claude practice voids these approvals for the changed files.