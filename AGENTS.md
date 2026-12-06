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

The current `renders/demo.mp4` is an unnarrated dummy-game validation clip. The AI players,
independent rules audit, narrated match videos and Shorts remain the production stages ahead.
