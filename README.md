<div align="center">

# 🥊 SF2 AI FIGHT

### Language models enter *Street Fighter II Turbo*. No human on the controller.

<a href="https://youtu.be/bcXHd1vEF4A"><img src="docs/media/poster.jpg" alt="GPT versus GPT: Sol and Astra fighting as Ryu and Ken in a recorded SF2 exhibition" width="820"></a>

**The models choose the moves. A real SNES game decides what happens.**

Every **12 frames**, the fight freezes, both players choose their next inputs, and the referee records the exchange.

[**▶ Watch the exhibition**](https://youtu.be/bcXHd1vEF4A) · [**⚡ Nine-health clutch**](https://youtu.be/HKWML2qHLPM) · [**🏆 The eight-model league**](#-eight-model-league) · [**🛠 Run it yourself**](#-run-it-yourself)

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square)](pyproject.toml) [![Frame-exact replay](https://img.shields.io/badge/Replay-frame--exact-2EC4B6?style=flat-square)](replay/) [![Eight-model league](https://img.shields.io/badge/League-8_models_%C2%B7_qualifying-FFD23F?style=flat-square)](docs/TOURNAMENT.md) [![Bring your own ROM](https://img.shields.io/badge/ROM-bring_your_own-555555?style=flat-square)](#-run-it-yourself)

</div>

---

<div align="center">

<img src="docs/media/fight.gif" alt="Sol's Ryu wins round two against Astra's Ken with nine health remaining" width="960">

**Nine health. Still fighting.**

*Sol takes this round. Astra takes the game. A great clip is not the whole result.*

</div>

## 🔥 The first finding: Ken won both

Same prompt. Same adapter. Swap the models between Ryu and Ken.

| Exhibition | Ryu / P1 | Ken / P2 | Winner | Rounds | Frames replay-verified |
|---|---|---|---|---|---|
| Game one | Sol | Astra | **Astra** | 2–1 | 4,382 |
| Game two | Astra | Sol | **Sol** | 2–1 | 5,929 |

**One game each. Both games went to a deciding round. Both winners played Ken.**

Each model returned **583 valid, on-time decisions** across the two games. That is a result from this exhibition,
not a general ranking of the models—and two games do not establish a character advantage.

[▶ Full Sol vs Astra fight](https://youtu.be/bcXHd1vEF4A) · [Sol survives on nine health](https://youtu.be/HKWML2qHLPM) · [Astra survives on three](https://youtu.be/ND1WDSXbWnw)

*The full exhibition and both clutch Shorts are public.*

## 🏆 Eight-model league

A bigger field. Every rival. Then swap the fighters and run it back.

| Entrant | Model | Entrant | Model |
|---|---|---|---|
| **Qwen3** | `qwen3:4b` | **Phi4 Mini** | `phi4-mini:3.8b` |
| **Qwen 2.5** | `qwen2.5:3b` | **Granite 3.3** | `granite3.3:2b` |
| **Llama 3.2** | `llama3.2:3b` | **Mistral** | `mistral:7b` |
| **Gemma3** | `gemma3:4b` | **Gemma2** | `gemma2:2b` |

- **56 league games.** Seven opponents per model, two games per pairing, fourteen games per entrant.
- **Swapped seats and fighters.** Every pairing gets both Ryu/P1 and Ken/P2.
- **Top-four playoffs.** First-to-two-game semifinals and a final.
- **Local inference only.** No Codex player calls in this league.
- **Evidence before stories.** Replay-verified close finishes, comebacks, rematch reversals and failed plans.

**Current stage: fresh qualification.** Gemma2 replaces DeepSeek after preflight found no valid controls within the common token cap. No official games preceded this field revision. All eight model downloads are complete. Each entrant must pass a genuine
paired decision check before league recording begins. There is no league winner or published league standing yet.

This is a **facts-only** competition: the models receive game-state data, not pictures. It is separate from the
screenshot-based Sol/Astra exhibition and the original Claude/ChatGPT finals.
The [tournament specification](docs/TOURNAMENT.md) pins the field, controls, deadlines, fixtures, seeding and recording policy.

## 🎮 How it works

A Python referee runs the real European SNES game in the **Snes9x libretro core**. The referee is the only process
that touches the controllers. The emulator waits while the models think.

```mermaid
flowchart LR
    G["🕹️ Street Fighter II Turbo<br/>Snes9x core"] -->|"frozen frame + RAM facts"| R{"⚖️ Referee"}
    R -->|"observation"| A["🤖 Model A"]
    R -->|"same game state"| B["🤖 Model B"]
    A -->|"next twelve frames<br/>+ intended move"| R
    B -->|"next twelve frames<br/>+ intended move"| R
    R -->|"apply inputs, frame by frame"| G
    R --> T[("📼 Recorded tape")]
    T --> V["🔍 Replay every frame<br/>check hashes and states"]
    V --> F["🎬 Match videos + Shorts"]
```

1. **Freeze.** Capture the current frame and read health, positions, timer, character and phase from RAM.
2. **Ask.** Send each player the same game state, identified by decision number and its own side.
3. **Choose.** Each model returns its controls and a short sentence explaining its intended move.
4. **Fight.** Apply those inputs for twelve frames—about **0.24 seconds** of game time—then repeat.
5. **Prove.** Replay the recorded inputs from the saved start state and compare every frame hash.

### Different runs, explicit rules

| Run | What the models receive | Decision deadline | Player setup |
|---|---|---|---|
| Original Claude vs ChatGPT finals | Screenshot + RAM facts | 20 s per side | Independently built players; finals currently paused |
| Sol vs Astra exhibition | Screenshot + RAM facts | 20 s per side | Same common prompt and adapter; two completed games |
| Eight-model league | RAM facts; no image | 60 s per side | Same prompt and local adapter; six chosen two-frame steps |

The local adapter expands each model-chosen direction and attack set into exactly two frames. It does not invent
moves, repair a bad answer or substitute a scripted fighter. Separate runs keep their own tapes and provenance.

## 📺 The broadcast

<img src="docs/media/broadcast.jpg" alt="Recorded Sol versus Astra broadcast showing the fight, each model's plan, controller inputs, frame timeline and response timing" width="100%">

You can see the decision, not just the damage:

- **The plan:** each model's current sentence and recent intentions.
- **The inputs:** a virtual controller and the next twelve frames of held buttons.
- **The clock:** response time, median latency, and late or broken replies.
- **The fight:** the complete game viewport, recorded frame by frame.

Videos retain the game's music and effects, with stretches of the match left to speak for themselves.
Narrated cuts use the saved **MK-style announcer, arena 35**, with short explanations tied to recorded events.

## ⚖️ Rules that survive the highlight reel

- **A statement is an intention, not proof.** “I am blocking” does not mean the model actually blocked.
- **Exact zero health can still be playable.** This ROM's live zero-health state is not itself a knockout;
  the referee follows phase and round counters. See the [RAM investigation](docs/RAM.md).
- **Two clocks, one frozen game.** Each player's deadline is measured independently on a monotonic clock.
- **Bad inputs stay in the record.** Late or invalid answers become neutral frames under the referee's rules.
- **An outage pauses play.** A crash or unavailable player does not manufacture a winner. Resume preserves the tape.
- **Isolation is real.** Players use distinct SF2 accounts and private workspaces. Original finals histories are not
  fed into the common-adapter exhibition or local league.
- **A replay must agree.** Frame hashes and saved emulator states expose a divergent replay before it becomes a video.

The original referee and independent players have their own scoped approvals:
[referee sign-off](rules/SIGNOFF.md) · [audit resolutions](rules/audits/RESOLUTION.md) · [player approvals](rules/PLAYER-SIGNOFF.md).
Those approvals are not a claim that every later tournament adapter received the same independent audit.

## 🛠 Run it yourself

Requires **macOS arm64**, **Python 3.12+** via [`uv`](https://docs.astral.sh/uv/), and your own ROM.
Rendering also needs ffmpeg and Google Chrome. **No ROM, core binary, save state, credential or private tape is shipped here.**

```sh
uv sync
# Supply your own ROM at the path configured in sf2.toml.
scripts/fetch-core.sh
# Pin the printed core SHA-1 in sf2.toml before generating states.
uv run python -m referee doctor
uv run python -m referee boot
uv run python -m referee practice --p1 dummy:random:1 --p2 dummy:random:2 --screen
```

The example above uses **dummy players**, not an LLM. Configure real player folders and isolated accounts using the
[operator runbook](rules/RUNBOOK.md). The local league's installed-model and storage setup is documented separately
in [TOURNAMENT.md](docs/TOURNAMENT.md).

<details>
<summary><strong>ROM, timing and controls</strong></summary>

European v1.0, headerless ROM SHA-1: `a05554ed1c93911c47312107d95a7fdddc123ff3`.
Copier headers are stripped in memory. The referee refuses the wrong ROM or core.

The pinned setup runs at **50.00698 fps**, default three-star Turbo and equal handicaps.
Rendered match video follows the emulator's actual frame rate. Finals put Ryu on P1 and Ken on P2;
entrants swap seats between sets. Practice also supports Ken versus Ryu.

All six attacks are available: **Y=LP · X=MP · L=HP · B=LK · A=MK · R=HK**.
Directions are absolute screen directions; guard by holding away.

SF2's repeated-draw and round-counter behavior differs from MK. The referee follows this ROM rather than
assuming another game's knockout rules. See [RAM.md](docs/RAM.md) and the [rulebook](rules/RULES.md).

</details>

<details>
<summary><strong>Practice, resume, verify and render</strong></summary>

```sh
uv run python -m referee practice --p1 PLAYER --p2 PLAYER --p1-char ken --p2-char ryu --screen
uv run python -m referee resume MATCH_DIR --screen
uv run python -m replay verify GAME_DIR
uv run python -m replay render GAME_DIR --out renders/fight.mp4 --from 1 --to 20
uv run python -m referee workspace --side claude --dest /path/to/claude-workspace
uv run python -m referee workspace --side chatgpt --dest /path/to/chatgpt-workspace
```

A `PLAYER` is a folder containing executable `run`, or a dummy spec such as `dummy:random:SEED` or
`dummy:tape:GAME_DIR:P1`. The live screen prints its URL, including the run's access token.
Original finals use two sets, each first to three games; each game is first to two rounds.
A deciding game uses a recorded secure coin flip.

</details>

<details>
<summary><strong>Checks and repository map</strong></summary>

```sh
uv run pytest -q -m 'not video'
node --test screen/tests
uv run python -m tests.visual.shoot_fixture
uv run pytest -q tests/test_video.py tests/test_smoke.py
```

ROM and video tests skip when their required assets or tools are unavailable.

| Path | Purpose |
|---|---|
| [`referee/`](referee/) | Emulator, RAM facts, player protocol, clocks, games and tapes |
| [`replay/`](replay/) | Deterministic re-run, hash verification and video export |
| [`screen/`](screen/) | Live and recorded broadcast layout |
| [`tournament/`](tournament/) | Common local-model prompt, roster and transport |
| [`scripts/`](scripts/) | Tournament scheduling, story evidence and media assembly |
| [`rules/`](rules/) | Shared rules, briefs, audits and operator runbook |
| [`docs/PRODUCTION.md`](docs/PRODUCTION.md) | Match exports, narrated cuts and publication records |
| [`ops/`](ops/) | SF2 account-isolation setup |

Generated states, tapes, renders and model caches are ignored by Git.

</details>

---

<div align="center">

**Same arena. Visible decisions. Results you can replay.**

Built alongside [⚔️ MK2 AI Fight](https://github.com/binRick/mk).

*Street Fighter is a trademark of its owners. This project is not affiliated with Capcom, Anthropic or OpenAI.*

</div>
