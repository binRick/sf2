# SF2 project instructions

Follow Richard's personal `check-claude-skills` and `commit-and-push` workflows.

## Videos and Shorts

Richard requested the approved **MK announcer voice** for all narrated SF2 videos and Shorts.
Read `~/.codex/skills/mortal-kombat-announcer-voice/SKILL.md` before producing narration.
Use the saved reference voice through `~/.claude/skills/mortal-kombat-announcer-voice/mk_voice.py`,
Qwen3-TTS 1.7B Base, with the approved **arena 35** effect. This is the saved original voice;
do not redesign it or substitute another narrator. Both long-form and vertical cuts use it.

Write a `voice/job.json` with `{"lines": [["voice/n01_intro.mp3", "Spoken text."]]}` and run:

```sh
uv run ~/.claude/skills/mortal-kombat-announcer-voice/mk_voice.py speak voice/job.json
```

Spell numbers as words, verify the spoken words, preserve reverb tails when mixing, and follow
`mixing-glitch-free-voiceovers` for soundtrack assembly. Let scene timing follow the generated clips.
The voice model runs on this Mac as its skill requires; heavy final video encoding runs on mini.
Keep generated voice clips and signatures under ignored `renders/` production directories.
Let Richard hear the narrated preview before uploading, as the voice skill specifies.

The current `renders/demo.mp4` is an unnarrated dummy-game validation clip. The referee is independently approved and tested, and both players are built and source-reviewed.
Final-source practice and deployed freeze checks have passed. Finals are in progress under `renders/operator/tapes/finals-20261206`.
The export worker in `scripts/production_watch.py` verifies and renders completed games on mini, then produces
the narrated match video and Shorts after a winner is recorded. Read `docs/PRODUCTION.md` for resume handling.
The MK intro voice preview is under `renders/production/voice/`; no match outcome has been narrated.

## Independent agents and isolation

Richard explicitly authorized separate Claude and Codex sessions for the SF2 referee audits and independent
player builds on 2026-12-05. Continue that work without requesting delegation approval again.
Use fresh read-only auditor sessions on the same pinned commit. Run player builders and their model calls only
as their respective `sf2claude` and `sf2chatgpt` accounts, after the manual administrator/login setup succeeds.
Do not launch either builder as the operator while waiting for account setup. Never reuse or modify MK accounts
or expose one player's source, prompts, training sentences or session history to the other builder.

## Multi-model tournament production

The active local-model league is documented in `docs/TOURNAMENT.md`. Preserve its
frozen protocols and the original paused finals. Minimize Codex usage: local
inference and reusable scheduling, replay and story-extraction scripts do the
bulk work. Keep audible stretches of in-game music/effects between sparse MK
narration lines, following the nine-health Short HKWML2qHLPM. Do not mention the
computer hardware names Mac or mini in audience-facing narration, captions,
titles, descriptions or thumbnails. Infrastructure belongs in internal notes.
