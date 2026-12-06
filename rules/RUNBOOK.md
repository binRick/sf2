# SF2 operator runbook

1. `uv sync`, then `uv run python -m referee doctor`.
2. `uv run python -m referee boot` generates both Ryu/Ken and Ken/Ryu starts.
3. Test the arena: `uv run python -m referee practice --p1 dummy:random:1 --p2 dummy:random:2 --screen`.
   Open the access-key URL printed by the runner. Each game writes its own tape.
4. Build separate player workspaces with `referee workspace --side claude --dest /path/to/claude-workspace`
   and the same command with `--side chatgpt`. Give each builder only its rendered BRIEF.md.
   Both read the same rules; each builds and practices its own executable `players/<side>/run`.
5. Review both players against RULES.md section 7. The SF2 rules and implementation need their own audit;
   MK sign-offs do not apply. Record training durations and practice counts.
6. Before finals, provision **SF2-specific** isolated accounts. `ops/setup-player-users.sh` is the setup helper;
   read it before running because it creates local users and sudo rules. It is not run by initial setup.
   Keep operator tapes private, outside player workspaces; do not expose either player's source to the other.
   Configure the absolute approved player folders and distinct `run_as` users in sf2.toml.
   Each account needs a `.sf2-env` and its own CLI subscription login. Do not reuse MK accounts.
   Use `/Users/Shared/sf2-shots` for screenshots. The finals runner checks readability as each player user.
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
