# Practice log and compliance report (real model games only)

Build started 2026-12-06 00:39:25 EST (wall clock, `date` at the first command). Compliance fixes started 01:09 EST.
All games run from the workspace root. "Latency" is the referee-measured `seconds` of my player's ok answers.
Mocked/fake-CLI runs (`tests/`), identity probes and single-decision validations are NOT counted as games.

## Compliance fixes (RULES.md section 7 review findings)

1. **No retries.** Exactly one model call per decision (`Job._run`). The first answer is sent as it is: a usable one as
   `{"decision","frames","say"}`; an unusable one (11 frames, opposite directions, bad sentence, ...) with the
   model's own `frames`/`say` values unchanged, or `{"decision","model_text"}` when it gave no object. The retry note
   (`RETRY_NOTE`, `MAX_TRIES`, `RETRY_IF_LEFT_S`) is gone. CLI errors are not retried either. Other keys of the
   model's object are never forwarded, so a model-written `"error"` can never become a down signal. Every decision's
   log line carries `CALLS=0|1`.
2. **Fixed facts template.** The coordinate-selected words ("to your right/left", "at your x") are gone. The facts
   line is always `dx = opponent x - your x = <signed>; |dx| = <abs>.` (`?` if a coordinate is missing).
3. **Screenshot required.** The current screenshot must be a readable PNG; otherwise the model is not asked, nothing
   is sent (the referee counts the decision late) and no down signal is sent.
4. **Identity enforced, not warned.** The CLI's init message must say `model == "claude-opus-5-5"`, have an explicit
   `tools: []`, no MCP servers, `apiKeySource` none and fast mode off; every assistant message must come from that
   model; the result's `modelUsage` must name exactly that model. Any mismatch (or a missing init) kills the call and
   fails the decision (nothing sent). The CLI gets an allowlisted environment only (`PATH HOME USER LOGNAME SHELL
   TMPDIR LANG LC_ALL LC_CTYPE TZ CLAUDE_CODE_OAUTH_TOKEN` + `DISABLE_AUTOUPDATER=1`): no API key, auth token, base
   URL, Bedrock/Vertex/Foundry switch, model/effort override, proxy or config dir. Arguments unchanged:
   `--model claude-opus-5-5 --effort low --tools ""`, `--setting-sources ""`, `--strict-mcp-config`.
5. **Down classifier.** Down only from structured CLI fields (integer `api_error_status` 401/403 -> auth, 429 ->
   usage_limit; the CLI's error enum `authentication_failed`, `rate_limit`, `billing_error`, ...; a
   `rate_limit_event` with status `rejected`) or an exact CLI diagnostic matched against a whole line
   (`Not logged in · Please run /login`, `You've hit your ... limit · ...`, `API Error: 429 ...`). Numbers are whole
   tokens (14290 is not 429); bare `oauth`/`credential`/`reset` text never matches. Everything else fails the decision
   honestly (nothing sent).
6. **Resume history.** Records above `last_retained_decision` are dropped only when the attempt changes; later
   decisions of the resumed attempt keep their own history and previous screenshot.
7. **Stopping.** SIGTERM/SIGHUP/SIGINT kill every live CLI process group (each CLI runs in its own group, out of reach
   of the referee's group signal), then exit; bye and stdin close do the same.
8. **Prompt.** Colours follow the character, not the seat (checked on screenshots of both pairings): Ryu white gi and
   dark hair, Ken purple gi and blond hair.

Tests: `tests/test_player.py` (fake CLI; 56 tests) covers each item, including the original eleven-frame answer sent
unchanged with one call, CLI init model/tools mismatches and result model mismatches, incidental `14290`/oauth text,
missing screenshot, resume history and SIGTERM to the player's process group.

## Follow-up compliance fixes (2026-12-06, second review)

9. **One strict, unambiguous answer.** `parse_answer`: the model's whole text must be ONE strict RFC 8259 JSON value
   (JSON white space around it allowed); a single code fence enclosing the whole text may be stripped, nothing else.
   `NaN`/`Infinity`/`-Infinity` anywhere (extra fields included), a number that overflows to infinity, duplicate keys
   at any level, nesting too deep, prose around the JSON, two objects, or two fences make it unusable, and the reply
   is `{"decision", "model_text": <raw text>}` (broken at the referee). There is no `{...}` span search and no choice
   between plans: an earlier 11-frame (or malformed) plan is never replaced by a later 12-frame one. A single
   unambiguous but unusable object still keeps its own `frames`/`say` unchanged.
10. **No joining of answer texts.** If the CLI stream carries more than one assistant text block, or the result text
    differs from the one assistant text, the texts are sent raw together as one unusable answer; the CLI's result
    (the later text) is never selected over them. Thinking blocks are not answer text.
11. **Classifier precedence.** Structured login/limit fields still win. Next, a known unrelated structured error
    (`invalid_request(_error)`, `max_output_tokens`, `overloaded(_error)`, `server_error`, ...; HTTP 400/404/413/5xx/529)
    is final: the textual fallback is not consulted, so an invalid_request about the output-token limit can never be
    `usage_limit`. The "You've hit/reached your ... limit" lines also no longer match token/output/context limits.
12. **Structured failures before init.** A failure result (`is_error` / non-success subtype) or a CLI API-error
    assistant message arriving before (or without) the init message now reaches the down classifier (e.g.
    `api_error_status: 429` -> `usage_limit`). A success result or a normal assistant message before init is still an
    identity failure. A call that carried any API-error assistant message is never played, even with a success result.
13. **Stop signals.** The SIGTERM/SIGHUP/SIGINT handler only records the signal and writes a byte to a self-pipe; it
    takes no lock, kills nothing and does not exit. The main loop (now `select` on stdin + the pipe) wakes and runs
    the same synchronized shutdown as `bye`: `cancel_all_calls` marks the player closing under the registry lock (no
    CLI can start afterwards; calls register before they can launch), then cancels each call, which waits on the
    call's lock until an in-progress `Popen` has published its handle and then kills that CLI's process group. Exit
    code 128+signal.

Tests: `tests/test_player.py` now has 107 tests (the 56 earlier ones, kept, plus 51 new): competing fenced plans
(11 then 12 frames), earlier malformed + later usable, two bare objects, prose, bare NaN/Infinity/1e999 in extra
fields, duplicate keys, deep nesting; two assistant texts and result-vs-text mismatch end to end; invalid_request +
output-token text, unrelated structured + limit/auth text; structured 429/401/auth/rate_limit before init end to end;
SIGTERM landing *during* a (deliberately slowed) `Popen`: shutdown waits for the handle and the launched CLI dies by
SIGKILL with no group left; SIGTERM before registration: no CLI ever starts; the handler only wakes the loop; idle
SIGTERM. The signal tests passed 5 repeated runs.

Validation of the final source: ONE genuine decision through `./run` (synthetic test-pattern screenshot, one model
call; not a practice game): init verified (claude 2.1.337, claude-opus-5-5, tools [], effort low), `CALLS=1`, a usable
12-frame reply in 2.98 s, clean exit on bye.

## Third review fixes (2026-12-06, invariant classes)

14. **One unambiguous first answer (stream).** `answer_parts`: every explicit text block of an assistant message is
    counted, in order, even an empty one, a blank one, one with a missing or non-string `text` (counted as `""`), and
    a string `content`. So an empty or invalid first answer is still the first answer: a later text block, or a
    result text other than it, makes the call `competing` and the raw texts are sent together as one broken answer.
    It is never replaced. `thinking`/`redacted_thinking` blocks are not answers. With no text block at all (thinking
    only), the result text is the one answer. Any other block (`tool_use` while tools are off, an unknown type, a
    non-object) fails the call at once (`CLI answer check failed`, CLI killed, nothing sent), even if a valid plan
    follows.
15. **No generic limit fallback (classifier).** The open `You've hit/reached your [^·]*limit` lines are gone. Text
    matches only the CLI's own account-limit names, taken from the 2.1.337 bundle (its rateLimitType -> limitName
    map): `limit`, `session`, `5-hour`, `weekly`, `Opus`, `Sonnet`, `Fable`, `usage credit`, `monthly (spend)`, plus
    `You're out of usage credits`, `Your org(anization) is out of usage ...`, `Claude AI usage limit reached|<ts>` and
    `API Error: 429 ...`. File size, upload, attachment, image, token, output, context and fast limits are always a
    plain `error`. Precedence: (1) the call's own structured status/code (401/403, 429, `rate_limit`,
    `rate_limit_error`, `billing_error`, auth codes); (2) a known unrelated structured error is conclusive; (3) a
    rejected `rate_limit_event` is now advisory and can never override (2); (4) exact text lines.
16. **Strict bare JSON first (parser).** `parse_answer` parses the whole text as one strict JSON value first, so
    literal ``` inside a string (a `say` quoting a fence) is just a character. Only if that fails, and the whole text
    starts and ends with ```, that single outer wrapper is removed and its content must be one strict JSON value. No
    fence is counted, searched for or unwrapped twice. Competing plans (bare + fenced, two fences, a fence inside the
    fence, prose before or after, an unclosed fence) stay broken. Duplicate keys (at any depth, even equal values) and
    NaN/±Infinity/overflowing exponents (`1e999`, `1E999`, `-1e400`, `1e+999`, `2.5E+308`, nested in extra fields)
    are rejected on both paths. Valid JSON integers of any length are read exactly (`sys.set_int_max_str_digits(0)`),
    so a long integer is never wrongly called non-JSON and a reply holding one can still be written.
17. **Cleanup under repeated cancellation** was inspected and needed no source change. Each call registers before it
    can launch, `Popen` runs under the call's lock, and `cancel()` waits on that lock for the published handle and
    then kills the group. It is idempotent. New tests prove it under load (below).

Unchanged and preserved: `--model claude-opus-5-5 --effort low --tools ""`, subscription-only allowlisted env, init /
assistant / modelUsage identity checks, the screenshot images (3x current, 2x previous, resize only), the fixed facts
template, one call per decision, the frames passed on unchanged, and the synchronized launch/SIGTERM shutdown.

Tests: `tests/test_player.py`: **232 passed** (`uv run --project ../.. python -m pytest tests -q`, run from
`players/claude`, 144.88 s). That is the 107 earlier tests, unchanged, plus 125 new parametrized cases from 20 new test functions:
- `test_embedded_backticks_and_optional_outer_fence_are_usable` (5), `test_competing_or_partial_fences_stay_broken`
  (8), `test_nonfinite_anywhere_is_broken_bare_or_fenced` (30), `test_duplicate_keys_anywhere_are_broken_bare_or_fenced`
  (8), `test_finite_exponents_and_huge_integers_are_strict_json`, `test_embedded_backticks_end_to_end_usable`;
- `test_empty_or_invalid_first_text_is_never_replaced` (11: empty first then valid, same message, after thinking,
  empty + differing result, missing/non-string text, string content, blank, invalid first, lone empty),
  `test_thinking_only_blocks_are_not_answers` (6), `test_non_answer_blocks_fail_the_call_even_before_a_valid_plan`
  (4), `test_answer_parts_unit`;
- `test_local_size_limits_are_never_a_usage_limit` (16), `test_actual_account_limit_diagnostics_are_usage_limit`
  (17), `test_structured_account_limit_is_usage_limit_whatever_the_text` (4),
  `test_known_unrelated_structured_error_stays_conclusive` (6), `test_rejected_rate_limit_event_alone_is_usage_limit`,
  `test_local_file_size_limit_end_to_end_is_not_down`, `test_actual_account_limit_end_to_end_signals_down` (2),
  `test_rate_limit_event_with_unrelated_error_end_to_end_is_not_down`;
- `test_repeated_cancel_during_launch_never_loses_the_handle` (4 threads hammering `cancel()` plus 5
  `cancel_all_calls()` during a slowed `Popen`: one launch, SIGKILLed, no group left, nothing starts afterwards),
  `test_superseding_decides_bye_and_repeated_sigterm_leave_no_cli` (6 superseding decides, then bye and 3 group
  SIGTERMs: every launched CLI is gone, no reply). The cancellation and signal tests passed 3 repeated runs.

Validation of this source: ONE genuine decision through `./run` (a synthetic 256x224 test-pattern screenshot, one model
call; not a practice game). Init verified (claude 2.1.337, claude-opus-5-5, tools [], apiKeySource none, fast mode off,
effort low), `CALLS=1`, a usable 12-frame reply in 2.56 s (api 1387 ms), exit 0 on bye, nothing else on stdout.

SHA-256 of the current source:
```
24278fe3bbce1aa27c4d5c153d3c5a0c6f663462c81ebff72f7d0df37b9a569b  player.py
2b14c50c371637a3144cb1b05fa2877b32cdf53583287d9bc64430547ea9bec7  prompt.md
ce5dd0ac90157da9010321c21b830e6596143994ecd98601dcde7322333e810b  pngscale.py
bdc577eccbe3203fb53c0e084ee1f836c91baedc4249d922ff08f2e0aa71da8d  run
ad4c551241be64bb03cf09f4e71b67737be7478dd9183ad2bafd61dd1646a02b  tests/test_player.py
```

## Games

- The original practice (193 decisions) ran with zero retries.
- The later practice on the corrected source was intentionally interrupted for this follow-up review. It is NOT a
  completed practice and is not counted as one.
- No full practice has been run on the follow-up or third-review source; the operator runs the final practice after
  source approval.
- A per-game summary table was planned for this file but is not filled in; I did not re-read tapes or logs for this
  follow-up.
