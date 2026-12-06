# SF2 AI Fight

Claude versus ChatGPT in **Street Fighter II Turbo** on a real SNES emulator, using the same referee,
tape/replay system and broadcast layout as [MK2 AI Fight](https://github.com/binRick/mk).

Every 12 game frames both players receive the same screenshot and RAM facts, then choose each frame's
buttons and give one sentence explaining their move. Each has its own 20-second deadline. The referee
records inputs, replies, timings, states and frame hashes for deterministic replay and video rendering.

![SF2 broadcast screen, dummy practice match](docs/media/match-screen.png)

The screenshot shows seeded random players. Both independent AI players are now built and source-reviewed; finals have not been played yet.
The arena, both character orders, recording, resume, live screen and replay are implemented.
Both independent referee audits approve the tested source; see [referee sign-off](rules/SIGNOFF.md) and [reports and corrections](rules/audits/RESOLUTION.md). [Player source approvals](rules/PLAYER-SIGNOFF.md) record exact hashes and validation scope; final-source practice and deployed freeze verification have passed. Finals results are pending.
This project inherits no MK sign-offs. Player builds await the dedicated SF2 account setup.

Narrated videos and Shorts use Richard’s approved **MK announcer voice, arena 35**.
The saved voice and production instructions are pinned in [AGENTS.md](AGENTS.md).

## Run

Requires macOS arm64, Python 3.12+ via `uv`, and your own ROM. Chrome and ffmpeg are used for video rendering.

```sh
uv sync
# ROM stays in ~/Downloads/Street Fighter II Turbo (V1.0) (E) [!].zip
scripts/fetch-core.sh
# If the downloaded core differs, pin its printed SHA-1 in sf2.toml before generating states.
uv run python -m referee doctor
uv run python -m referee boot
uv run python -m referee practice --p1 dummy:random:1 --p2 dummy:random:2 --screen
```

This setup pins **European v1.0**, headerless ROM SHA-1
`a05554ed1c93911c47312107d95a7fdddc123ff3`. Copier headers are stripped in memory. The ROM is never copied
into the repository. The locally installed core is the same pinned build used by MK.

The ROM runs at **50.00698 fps** with the default three-star Turbo setting and equal handicaps.
Twelve frames are approximately 0.24 seconds. Video uses the emulator's actual frame rate.
P1 is Ryu and P2 is Ken in finals; entrants swap seats between sets. Practice also supports Ken versus Ryu.
All six attacks are available: Y=LP, X=MP, L=HP, B=LK, A=MK, R=HK. Block by holding away.

## Commands

```sh
uv run python -m referee practice --p1 PLAYER --p2 PLAYER --p1-char ken --p2-char ryu --screen
uv run python -m referee resume MATCH_DIR --screen
uv run python -m replay verify GAME_DIR
uv run python -m replay render GAME_DIR --out renders/fight.mp4 --from 1 --to 20
uv run python -m referee workspace --side claude --dest /path/to/claude-workspace
uv run python -m referee workspace --side chatgpt --dest /path/to/chatgpt-workspace
```

A PLAYER is a folder containing executable `run`, or `dummy:idle`, `dummy:random:SEED`, or
`dummy:tape:GAME_DIR:P1`. The two AIs build their own players from the same brief in separate workspaces.
Finals use two sets, each first to three games; each game is first to two rounds. A deciding game uses
a recorded secure coin flip. Finals require distinct isolated accounts, configured separately from MK.

SF2 handles repeated draws differently from MK: the ROM can credit both fighters a round and eventually
end a bout without either reaching two wins. The referee follows the ROM, preserving those counters;
a no-winner bout is replayed. See [RAM verification](docs/RAM.md), [rules](rules/RULES.md),
and the [operator runbook](rules/RUNBOOK.md).

## Checks

```sh
uv run pytest -q -m 'not video'
node --test screen/tests
uv run python -m tests.visual.shoot_fixture
# On mini, with the same local ROM/core/state setup:
uv run pytest -q tests/test_video.py tests/test_smoke.py
```

ROM tests skip when the ROM or core is absent. Core binaries, ROMs, states, tapes, renders and credentials
are git-ignored. `referee/` runs games, `replay/` verifies and renders tapes, `screen/` draws the broadcast,
`rules/` contains the shared specification and player brief, and `ops/` contains isolation setup.

Street Fighter is a trademark of its owners. This project is not affiliated with Capcom, Anthropic or OpenAI.
