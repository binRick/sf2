# SF2 operator runbook

1. `uv sync`, then `uv run python -m referee doctor`.
2. `uv run python -m referee boot` generates both Ryu/Ken and Ken/Ryu starts.
3. Test the arena: `uv run python -m referee practice --p1 dummy:random:1 --p2 dummy:random:2 --screen`.
   Open the access-key URL printed by the runner. Each game writes its own tape.
4. Audit the shared rules and referee read-only with both sides, fix blockers, and record the reviewed commit.
   MK sign-offs do not apply. Before handing over the build workspaces, provision **SF2-specific** accounts
   with `sudo bash ops/setup-player-users.sh`. The helper creates `sf2claude`, `sf2chatgpt`, their private
   homes and workspaces, the SF2 group/sudo rule, read-only shared ROM/core/start states, and a shared
   screenshot root. It requires the operator's administrator password and each CLI subscription login.
   Never send passwords or tokens to an agent. Do not reuse MK accounts or run the two builders as the operator.
5. Give each builder only its own `/Users/<account>/workspace/BRIEF.md`, and launch it as that account.
   The helper uses `referee workspace --side claude|chatgpt` to copy identical rules and referee code;
   no other player's folder is included. Both sides build and practice `players/<side>/run` independently.
   Record actual training durations, practice counts, results and model latencies.
6. Review both completed players against RULES.md section 7. Keep operator tapes private and outside player
   workspaces. Configure the approved absolute player folders and their designated `run_as` identities
   in the operator's sf2.toml. Each account has its own `.sf2-env` and subscription login.
   `/Users/Shared/sf2-shots` is readable but not writable by either player. The finals runner checks this
   and rejects overlapping tape/screenshot paths on start, resume and before each game.
7. `uv run python -m referee match --claude /approved/claude --chatgpt /approved/chatgpt --screen`.
   Finals refuse the default empty `run_as` values until isolation is configured. Practice works immediately.
   A paused run exits 2 and prints `referee resume MATCH_DIR`. A resume kills stale player processes,
   retains completed decisions, and records the new attempt in the tape.
8. Verify each game with `uv run python -m replay verify GAME_DIR`. Render with
   `uv run python -m replay render GAME_DIR --out renders/fight.mp4`. Run heavy encoding on mini.
   The encoder uses the core's PAL frame rate and exact game audio. `--from N --to M` renders a decision range.

`SF2_SHOTS_ROOT=""` puts practice screenshots beside tapes; finals require a shared folder outside
both the operator home and tape folder. Never publish ROMs, emulator cores, save states, private tapes,
CLI credentials or built player workspaces. The tracked demo image is a genuine dummy match.

For narrated videos and Shorts, use the saved MK announcer voice with arena 35 as specified in
[AGENTS.md](../AGENTS.md). Keep the raw game replay separate from the narrated production cut.

Winnerless games repeat under the published format without a numerical retry cap. If both players remain
passive, the operator may pause the run; it must never invent a winner to break the tie.
