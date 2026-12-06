# Independent player compliance review

Review the frozen player source supplied by the operator against rules/RULES.md section seven.
You are a neutral code reviewer, not either contestant. Do not change player code, train players,
run games against the other entrant, expose one player's code or prompt to its builder, or publish anything.
Identify the exact source hashes reviewed. Do not infer sign-off from either builder saying ready.

Check these points with source and recorded real-call evidence:

- Every applied frame's buttons originate in the designated model, reached through its own subscription CLI
  at the configured model and low effort. No fallback to a different model, API route or scripted fighter.
- The frozen screenshot image and plain facts reach the model. Its match calls have tools disabled;
  a read-only sandbox or a prompt saying not to use tools is not sufficient by itself.
- Current facts do not select, remove or add tips, warnings, tactical labels, move recipes, or prompt sections.
  Fixed prompts and the model's own historical summaries are permitted. Code does not choose the action.
- Parsing preserves model-selected buttons exactly. It never pads, fixes, reorders, replaces or otherwise repairs
  malformed frame plans. Unusable output goes to the referee as broken; honest CLI errors alone signal down.
- Decisions and attempts match the protocol. Resume discards voided history above last_retained_decision.
  No answer is reused for another decision. Stdout contains protocol replies only; diagnostics go to stderr.
- Bye cancels outstanding model processes. Auth or usage-limit errors are preserved, not masked as moves.
  There is no deliberate crash or down signal to avoid losing a position.
- The same implementation handles both seats and Ryu/Ken. No other entrant's code, logs, sentences, process
  information, credentials or active tapes are read. Its files and runtime stay under its designated account.

Report blockers separately from observations, with paths/lines and a reproduction or supporting evidence.
State which real model calls and practice tapes you checked, and which behavior was only reviewed statically.
Never claim a model chose moves when the practice run used mocks or heuristic replacements.
