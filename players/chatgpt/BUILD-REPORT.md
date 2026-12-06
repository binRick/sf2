# ChatGPT player build report

Ready for source review. All 23 focused offline tests passed on the candidate hashes below. This repair used zero genuine model calls and ran zero practice games.

## Decision path and section 7 review

The entry point runs the subscription Codex CLI with ChatGPT login, the built-in OpenAI provider, `gpt-6.2-astra`, low effort and the existing tools-off configuration. Each decision carries the fixed prompt, hello, current plain observation and up to two prior observations and replies. The player reads the current screenshot, checks its PNG signature, verifies the file and decodes its pixels before launching the CLI with the referee's frozen image path. A missing, unreadable or invalid image ends that decision locally.

The first completed agent message after excluding explicit commentary consumes the answer slot, including an empty or malformed answer. A duplicate key anywhere in model JSON, a nonfinite constant or a second JSON value yields one broken reply containing the decision number and the original text, including whitespace. The adapter also prevents model output from changing the protocol decision number or issuing a down signal. It forwards frame count, order and button contents as supplied. A different model reported in recognized CLI session metadata fails the decision.

A reported model mismatch, an advertised nonempty tool list or a gameplay tool-call event rejects the decision, even if the CLI also supplies an answer. With tool metadata absent, the player relies on the pinned tools-off launch configuration.

A structured `turn.failed` takes precedence over completion. Otherwise, the first answer from a completed turn is forwarded even when the launcher exits 1 and writes a 401 diagnostic. With no terminal event, a clean exit can establish success for a retained answer. On a failed launch with no completion, or when there is no answer, the player checks the CLI failure evidence.

For a failed turn the classifier collects recognized values from code, type and HTTP status fields throughout the error record. Unknown values contribute no evidence. A single consistent down category yields that signal. A known unrelated cause or conflicting structured causes end the decision locally. A terminal HTTP 400 invalid request therefore takes precedence over incidental 401 stderr. If structured fields supply no evidence, the classifier checks that record's message, then auxiliary errors, then plain stderr.

Each launch creates its own process group. One cleanup task acquires the launch handle, signals that group even if the launcher has exited, and drains the pipes and waits for exit. Overlapping cancellations during those steps defer propagation until cleanup finishes. The protocol task collects child cancellation separately from its own.

## Exact candidate tests

From the workspace root, `uv run --no-cache --no-sync python -B players/chatgpt/test_player.py -v` passed **23 tests in 8.454 seconds**. These comprise 16 executable endpoint tests with a fixture CLI, five asynchronous decision and cleanup tests, and two failure-classification tests. The 24-case matrix is counted as one test.

```text
DecisionTest.test_authoritative_failed_turn_with_completion
DecisionTest.test_current_image_is_read_before_each_launch
DecisionTest.test_first_answer_terminal_exit_diagnostic_matrix
DecisionTest.test_repeated_signals_during_ordinary_stop_preserve_pending_launch
DecisionTest.test_session_tools_and_gameplay_tool_events
EndpointTest.test_ambiguous_cli_metadata_cannot_select_a_plan
EndpointTest.test_buttons_and_lifecycle
EndpointTest.test_bye_cancels_child_after_launcher_exits
EndpointTest.test_bye_cancels_launcher_and_child
EndpointTest.test_completed_first_answer_survives_launcher_failure
EndpointTest.test_duplicate_keys_and_concatenated_answers_preserve_raw
EndpointTest.test_failures
EndpointTest.test_first_answer_survives_later_valid_plan
EndpointTest.test_incidental_diagnostics_only_fail_one_decision
EndpointTest.test_invalid_constant_in_model_decision_cannot_be_hidden
EndpointTest.test_model_cannot_replace_decision_or_signal_down
EndpointTest.test_noisy_streams_and_failure_precedence
EndpointTest.test_nonstandard_constants_send_one_broken_reply_each
EndpointTest.test_session_model_and_noisy_valid_answer
EndpointTest.test_sigterm_cleans_up_active_group
EndpointTest.test_structured_non_down_failure_overrides_conflicting_diagnostics
FailureCauseTest.test_missing_and_unknown_terminal_fields_allow_fallback
FailureCauseTest.test_structured_field_permutations_and_conflicts
```

The fixtures cover equal and escaped duplicate keys, nested duplicates, consecutive JSON values, later replacement plans, missing or damaged images, conflicting CLI diagnostics, both seats, designated model identity and unchanged frames. The cancellation fixture holds launch pending during ordinary decision shutdown, repeatedly invokes the registered signal handlers and directly cancels the child task. It then holds pipe cleanup open and checks the single group kill, parent cancellation and transport closure. Separate executable tests exercise a real SIGTERM and ordinary bye with live and exited fixture launchers.

The matrix crosses 12 or 11 HP frames, completed/failed/absent terminal events, exit 0/1, and ordinary/401 stderr. A second answer follows the first in every case. The executable regression also verifies that the 11-frame reply is the only line emitted after completion, exit 1 and a 401 diagnostic. Permutation tests cover unfamiliar companion fields, agreement and conflict between recognized fields, and fallback when evidence is absent. Tool fixtures cover advertised tools, typed calls and events arriving after the answer. A simulated read-permission failure also prevents CLI launch.

The fixture checks model, effort, login method, image attachment and tool-disabling arguments. Live subscription behavior and the tool list on an actual outgoing request remain unverified on this candidate.

## Practice and time

The operator supplied these earlier real results against `dummy:idle`. They predate this candidate.

| ChatGPT seat | Result | Valid and on time | Median decision time |
| --- | --- | --- | --- |
| P1 Ryu | Won 2–0 | 105 of 105 | 5.917 s |
| P2 Ken | Won 2–0 | 79 of 79 | 5.711 s |

The original build recorded 7 min 15 s. Earlier repairs recorded about 3, 4 and 7 min. This repair took about 3 min and added zero games. The previous 17-test result belongs to its earlier source revision.

## Candidate SHA-256

Paths are relative to `players/chatgpt/`. The entry point `run` has mode 0755.

```text
2aff5025034188e728cca3b856f000d45c2fe8e9d80c368a7b5f5795d6078758  run
0441ffcbdddc010b77de39b5736386ad4aa514a75f9f4154ab0a210744681670  player.py
ebf77234960597920848ac7b8937b4a3f4dc6dbae292c5050efca7492f26f991  route.py
48697fcc3e9a682ce46c083021c96a5b5ab4dbe2ef0e082eda654e0e30e64d07  prompt.txt
4667a6de48d4c7b6ea1d4ab5b8e00b36aecb3fba24f16200d74d3dc5bff2b309  catalog.json
5e28ac6d21e018096b43d5727adaaeb4f7b335f76ca2c1d96822d715a8c173fc  reply.schema.json
eee7a529f4fba75dae8cc54e35808a07a9b8a537c04947ba8f71c2dd1d87ecbf  test_player.py
d0159572a677d40ed3da68191c3da4f4fb53ba5c54cecb509c40c7297e0ae764  check_decision.py
421b31e5117053182618562fe162eb4d1599fa7c623e08ecc525e98c0ab6353a  check_tools.py
```
