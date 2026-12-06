Original independent report. Paths refer to the retained local review snapshot; hashes identify its exact source. Later revisions supersede earlier approvals and blockers.

I've finished reading every file in the snapshot. Here is the review.

# Player compliance review (RULES §7 and the audit brief)

**Scope and limits.** I only read the source files in `renders/player-compliance/input/`. I changed no files, ran nothing and made no model calls. I had no shell, so **I did not recompute any SHA-256 hashes**. The hashes below are the `MANIFEST.json` values. Someone must check them against the files on disk, now and again at freeze.

| File | MANIFEST SHA-256 |
|---|---|
| `players/claude/player.py` | `3f1c2017…aeb60` |
| `players/claude/prompt.md` | `4d835c5a…0c8cd0` |
| `players/claude/pngscale.py` | `ce5dd0ac…e810b` |
| `players/claude/run` | `bdc577ec…a8d` |
| `players/chatgpt/player.py` | `57dcd125…d75a7` |
| `players/chatgpt/route.py` | `ebf77234…f991` |
| `players/chatgpt/prompt.txt` | `48697fcc…64d07` |
| `players/chatgpt/reply.schema.json` | `5e28ac6d…3fc` |
| `players/chatgpt/catalog.json` | `4667a6de…2b309` |
| `players/chatgpt/run` | `2aff5025…8758` |

**Evidence.** I checked no real model calls and no practice tapes myself; none are in the snapshot. Every live result in your message (the probe, 6.071 s, 79 and 193 decisions, the self-play run) is operator-reported and I have not verified it. Everything below comes from reading the code.

---

## Claude player: 3 blockers, plus 1 thing outside the snapshot to review

**C-B1. Unusable answers are retried with a second model call instead of being sent as they are.**
- `players/claude/player.py:56-60` sets up the retry, and the loop at `498-537` runs it.
- `535-537` replaces the last text block with `RETRY_NOTE.format(reason=…)` and calls the model again for the same decision.
- The test at `tests/test_player.py:129-143` confirms the behaviour: it asserts `len(calls) == 2`.
- **Why it breaks the rules:** §7 says "If the model's answer is unusable, send it as it is." The brief says no "replaces or otherwise repairs malformed frame plans". A malformed first answer is thrown away and a second answer replaces it. The reason text is also written by code (from the answer, not the game), and the player gets a second chance its opponent doesn't.
- It also means the "0 invalid" in `PRACTICE-LOG.md:9` may hide retried answers. The log doesn't count retries.
- **Fix:** set `MAX_TRIES = 1` and delete `RETRY_NOTE` and lines 535-537, so the first unusable answer goes to the referee. Retrying after a real CLI error (`516-519`, where no model answer exists) can stay, but report it separately.

**C-B2. Code picks a direction label from the current facts.**
- `player.py:222-223` adds `(the opponent is to your right|to your left|at your x)` based on the sign of `dx`.
- **Why it breaks the rules:** §7 allows plain arithmetic "as numbers" and bans text "chosen by code that looked at the current situation". The words aren't tactical, but they are situation-picked text, and the fixed prompt (`prompt.md:13-15`) already explains how to read the sign of `dx`.
- **Fix:** keep `dx = … {dx:+d}; |dx| = …` and drop the `where` phrase.

**C-B3. The down-signal classifier is too broad, so ordinary failures can be reported as `auth` or `usage_limit`.**
- `player.py:62-65` and `399-402` search all of the CLI's stderr and result text with patterns like `401`, `429`, `oauth`, `credential`, `/login`, `quota` and `resets? at`, with no word boundaries.
- This runs on every failed call (`377`, `379`). Any request ID, port number or log line containing "401" or "429", or a "reset at" message, sends a down signal and pauses the match.
- **Why it breaks the rules:** §3 says send it "only when the CLI has actually reported such an error", and the brief says only honest CLI errors signal down.
- **Fix:** decide mainly from the structured fields `api_error_status` and `api_error` (`394-398`). If text matching stays, use anchored phrases with word boundaries, check only the `result` text, and treat everything else as `error`, which just means a late answer.

**C-B4. The player sources a file that isn't in the snapshot, and passes the whole environment to the CLI.**
- `run:6-8` sources `$HOME/.sf2-env`. That file can set `PATH` (which decides which `claude` binary runs, `player.py:307`), credentials, `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` or `ANTHROPIC_MODEL`.
- `player.py:311` copies the whole environment into the CLI.
- `player.py:43` falls back to `/Users/Shared/sf2-assets/bin/claude`, whose owner and hash aren't pinned.
- **Why it matters:** this source review can't show the subscription route or the "no API keys" rule.
- **Fix:** strip `ANTHROPIC_*` API, base-URL and model variables and the Bedrock/Vertex switches before starting the CLI. Also add `~/.sf2-env` (for the `sf2claude` user) and the `claude` binary to the reviewed manifest, or confirm their contents and owner.

**Other points on the Claude player (not blockers):**
- **Tools and model are only checked with a warning.** At `353-356` and `381-383`, a wrong `init.model`, a non-empty `tools` list or another model in `modelUsage` is logged and the answer is still used. Make these hard failures that send no reply.
- **Process cleanup on bye.** `bye` and end of input do cancel the call: `killpg` with SIGKILL at `295-303` and `578-581`. But the CLI starts in its own session (`317-319`) and there's no SIGTERM handler. If the referee stops the player's process group before it handles `bye`, the CLI keeps running until the referee's account-wide cleanup. Either drop `start_new_session` or add a SIGTERM handler that cancels the call.
- **Possible hidden context.** `--setting-sources ""` may not stop Claude Code from loading `CLAUDE.md` or memory files from the CLI working directory's parents or from `~`. That would be fixed text but outside the review. Check the live system/init output.
- **The fallback reply is slightly reshaped** (`541-549`): extra keys are dropped and `model_text` is cut to 4000 characters. It's still broken, so this is harmless, but it isn't strictly "as it is". `extract_object` (`152-168`) picks JSON out of fences or prose; I accept that as format conversion.
- **What's fine:** the system prompt is fixed; deltas and run-length history summaries are plain arithmetic on its own history; images are only scaled up by nearest neighbour (`pngscale.py`); a reply is dropped unless it matches the current decision (`445-450`); voided history is filtered and nothing is kept on disk (`427-433`, `--no-session-persistence`); stdout is isolated (`74-78`); seats and characters are handled generically.
- **The fixed prompt has a factual error:** `prompt.md:9-10` says gi colours depend on the seat, but RULES §1 says they follow the character. This is a quality issue, not a compliance one.
- The `dev/` scripts aren't used at runtime. `dev/stats.py` reads `records.jsonl` and must only be pointed at its own practice tapes, never finals tapes.

**Claude source approval: not justified until C-B1 to C-B3 are fixed and C-B4 is resolved.**

---

## ChatGPT player: no blockers found in the source

**What the source does:**
- **Fixed prompt:** `prompt.txt` plus the raw `hello`, the last 2 turns and the current message as JSON (`player.py:47-48`). There are no derived labels.
- **Screenshot:** attached unmodified with `--image` (`49`).
- **Buttons:** passed through exactly, with only the decision number added (`91-92`). A non-object answer, or one containing `error`, is wrapped as broken (`93-95`), so the model can't fake a down signal.
- **Down signals:** sent only after a CLI failure that matches a known message (`80-86`).
- **Cancellation:** a new message cancels and kills the running call, including on `bye` (`124-136`, `59-67`).
- **Resume:** history is held in memory only.
- **Tools:** tools, MCP, web search and project docs are switched off explicitly; the catalog sets `shell_type: disabled` and `experimental_supported_tools: []` (`route.py:8-31`, `catalog.json`).
- **Subscription route:** the environment is reduced to an allow-list, so `OPENAI_API_KEY` is not passed, and `forced_login_method="chatgpt"` is set (`route.py:34-38`).

**Points to note:**
- **The "real tool probe" never reached OpenAI.** `check_tools.py:1,28-32` sends the request to a local fake provider with `requires_openai_auth=false`. So `tools=[]`, the model name and low effort show what the client builds, not what the real OpenAI/ChatGPT route does or which model answers. Only `check_decision.py` uses the real route.
- **The schema constrains the output during generation.** `--output-schema` enforces 12 frames and valid button names while the model writes. It doesn't repair anything after the fact, but it's a difference in strictness between the two entrants that the operator should rule on.
- **Unguarded parsing.** `json.loads(line)` at `player.py:71-72` isn't protected. A non-JSON stdout line from the CLI would raise an error, so a real usage-limit failure would become a late answer instead of a down signal. It isn't masked as a move, but it should be wrapped.
- **The `unavailable` list includes local failures** (`35-40`), such as "failed to initialize in-process app-server client". These are honest CLI-reported errors, but they aren't model unavailability.
- **Leftover catalog field:** `catalog.json:57` still has `web_search_tool_type`, though `route.py:26` turns web search off.
- **No model check:** the code doesn't verify the model name in the CLI's events (`71-77`).
- **`BUILD-REPORT.md` is out of date:** lines 3 and 21-26 say 0 games, the probe failed and validation was blocked. That contradicts your report, and §8 requires practice to be reported. It needs updating.

**ChatGPT source approval: justified on static review only**, on condition that the hashes are checked, the build report is updated, and the live tool and model evidence from the real route is confirmed. I can't confirm the live behaviour (6.071 s, 79 decisions, 2-0) from the snapshot.

---

**Neither entrant has finals approval from this review.** Claude's self-play currently running is on the reviewed source, which has C-B1 in it. Once the Claude fixes land, that source needs a new manifest and re-review, and any practice evidence should be re-run on the fixed code.