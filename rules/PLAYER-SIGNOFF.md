# Independent player source review

Candidate source commit: `9125234fbec24c95c59cd872e5d7e9d58f81f3bd`. Finals approval remains pending final-source practice and deployed freeze checks.

- Claude runtime SHA-256: `24278fe3bbce1aa27c4d5c153d3c5a0c6f663462c81ebff72f7d0df37b9a569b`. [Round-five independent reproduction review](player-audits/round5-chatgpt.md) approves this source for final practice. The [static Claude review](player-audits/round5-claude.md) also approves it.
- ChatGPT runtime SHA-256: `d06d74f2da657eab30ff956e2ea80eb3c2767c1ebaee1689b0d16d829ef11fc7`. [Focused independent re-review](player-audits/round6-chatgpt.md) approves this source after reproducing the prior terminal-message failure and confirming the fix.

Builder checks: Claude 232 tests, ChatGPT 25 tests. Genuine current-source image-and-facts calls succeeded for both designated low-effort subscription models; Claude verified its init model and empty tool list. ChatGPT's local probe inspected an empty outgoing tool list; it does not attest to the serving backend. Commands and source pin the subscription model and disable tools. No current-source full practice is claimed here while those runs continue.

Earlier practices used superseded adapters: Claude won 2–0 against random:7 over 193 decisions (all first answers, zero retries, zero invalid/late, median 2.97 seconds). ChatGPT won 2–0 against idle as P2/Ken over 79 decisions (median 5.711 seconds) and as P1/Ryu over 105 decisions (median 5.917 seconds), both with zero invalid/late. Extra Claude self-play and an earlier corrected practice were intentionally stopped when source revisions became necessary; neither counts as completed.

Builders received only their own review findings. No opponent source, prompts or tapes were supplied to them. Actual players run as sf2claude and sf2chatgpt; repository copies are source archives. Final source hashes, launcher modes, shared assets and screenshot permissions must match before finals. Raw reports distinguish static review, offline reproductions and operator-reported live evidence.
