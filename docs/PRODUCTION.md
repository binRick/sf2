# Finals export worker

The referee runs locally under the private operator profile. Gameplay models run only as their designated SF2 accounts. The export worker never sends inputs, changes tapes, resumes a paused match, or publishes anything.

Run from the repository after the approved referee, native-account players, final-source practice and freeze checks pass:

```sh
uv run python -u scripts/production_watch.py \
  --match renders/operator/tapes/finals-20261206 \
  --match-pid CURRENT_REFEREE_PID
```

The worker stages the approved referee/replay source on `mini`, verifies the core and ROM, and waits for completed games. Each completed tape is copied privately, replay-verified frame by frame, and rendered through the broadcast page at the core's PAL rate. Raw renders stay on mini under `~/sf2-production-20261206/output/raw/`.

The current mini configuration uses the verified ROM, core and start states under `/tmp/sf2-validation-20261205/`. The cached local speech-check model is under `/tmp/sf2-production-cache/whisper-small-mlx/`. Doctor checks refuse missing or mismatched game assets. The SSH destination is private, mode 0700.

When the match is complete, the recorded set results determine the winner. The saved MK announcer tool generates the winner line on this Mac, with arena 35. It never runs Qwen on mini. Mini transcribes that line locally, then assembles:

- `sf2-ai-fight.mp4`: a 1920×1080 narrated introduction, every completed game in order, and the recorded winner.
- One `*-short.mp4` per game: a 1080×1920 crop retaining the complete game viewport, explicit AI/character labels and the recorded game outcome, with the MK Shorts introduction.

Every audio edge is faded. Reverb tails are retained. Game transitions fade to silence where no overlapping audio exists. Loudness uses one measured fixed gain, not a gain-riding normalizer. The final exports must pass audio checks, exact frame counts, dimensions, A/V duration checks and full decoding. A human visual/listening review is still required before upload.

The synthetic end-to-end pilot passed landscape and vertical exports, steady-gain and click checks, exact frame counts, A/V duration differences below one millisecond, full decoding and a portrait-layout spot-check. Synthetic footage is only in mini's separate `smoke/` folder and is never used in match exports.

Watch `renders/production/STATUS.json` and `renders/production/worker.log`. A lock prevents duplicate workers. A paused match or an unexpectedly ended referee stops the worker without inventing a result. During a resume, the old paused entry remains until the game finishes; the worker follows the supplied live referee PID rather than treating that stale entry as a new pause. Resume the referee explicitly, then restart the worker with its new PID; already-rendered games are retained. If the laptop lacks room for finished files, the worker leaves them on mini and records their location instead of filling the disk. Otherwise it copies checked exports into `renders/production/final/`.

The worker's final status says that exports await human visual/listening review. It does not upload, schedule, send messages or alter account settings.

## Curated Shorts before the match ends

`video/highlights.json` defines two distinct set-one highlights, their source offsets,
timed narration, captions and recorded game results. It does not declare a match winner.
The generated clips and voice job live under ignored `renders/production/highlights/`.
Generate the saved MK voice on this Mac; stage the manifest, voice clips,
`scripts/mix_highlights.py` and `scripts/mix_production.py` on mini. From mini's
production directory, run:

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin uv run --python 3.12 --with numpy --with soundfile \
  python mix_highlights.py highlights/manifest.json
```

The renderer retains the full gameplay viewport and recorded game music/effects,
ducks the bed smoothly under narration, preserves speech reverb tails, and uses a
fixed measured master gain. It holds the final replay frame while displaying the
recorded result. Review speech transcripts, run the voice-tail and final audio
checks, verify A/V durations, and inspect each encoded cut before publication.
The two initial exports passed full decoding, 1080×1920 dimensions, 50 fps,
matching A/V durations and clean audio checks. Narrated review and thumbnail
selection are still required before upload.

## Sol versus Astra exhibition

The Claude finals are preserved at `renders/operator/tapes/finals-20261206` while
Claude's subscription is unavailable. The separate exhibition uses GPT-6.2 Sol
and GPT-6.2 Astra, both low effort, the same reviewed transport adapter, and the
same new prompt in `video/exhibition-prompt.txt`. It does not use either finals
player's private history. Each model runs under a distinct SF2 account, with a
separate CLI profile. Internal `claude`/`chatgpt` account bindings remain for the
referee's isolation checks; recorded `ai` labels and model IDs identify SOL and
ASTRA in the live screen and replay. Legacy tapes retain their previous labels.

`scripts/prepare_exhibition.py` stages the profile and hashes its source under
`renders/exhibitions/sol-astra-20261206/`. It refuses to restage a used recording
profile. Native-account transport tests and offline outgoing-request inspection
must pass, then `scripts/check_exhibition.py` checks one genuine screenshot and
facts decision from each model within the twenty-second deadline.

`scripts/record_exhibition.py` records one game per seat order, keeping Ryu on P1
and Ken on P2. It sends completed tapes to mini for frame-by-frame verification
and broadcast rendering while the next game runs. It stops on a player outage;
it never substitutes an idle player or fabricates a result. Status, live screen
URLs, process IDs and logs stay under the exhibition directory. Restarting the
worker retains completed games and renders; an unfinished game requires explicit
resume with the prepared operator profile. Raw videos are on mini under
`~/sf2-sol-astra-20261206/output/raw/`. These are two exhibition games, not a
replacement result for the paused finals or a general model ranking.

`scripts/mix_exhibition.py` assembles the two full replays with narration over
continuous gameplay, a character-swap explanation and a recorded-results tail.
It checks that overlay encoding preserves every source frame, resets the complete
video onto one PAL frame clock, and uses strict full decoding to reject timestamp
errors. A separate pilot under mini's `smoke/` folder passed 2,648 frames, clean
steady-gain audio checks and a 0.6 ms A/V duration difference. Pilot footage is
never a source for the published exhibition. `mix_highlights.py` accepts per-cut
`labels` for the Sol/Astra seat order.

Game one completed with Astra (Ken) winning 2–1 over Sol (Ryu). Both models made
222 valid, on-time decisions; mini verified all 4,382 replay frames. Sol's
round-two win ended with nine health after a nine-versus-three exchange. The
isolated reconstruction of that round's final decision confirms the nine-health
result. `video/sol-astra-clutch.json` curates that round without implying Sol won
the game. Highlights can specify an `end` as well as a `start`; the renderer trims
before adding its result hold so later gameplay cannot leak into a round cut.
A range pilot confirmed that the held frame stays unchanged after the chosen end.
The 29.8-second clutch export passed strict decoding, 1,490 frames, matching A/V
durations and clean, steady-gain final audio. One raw voice-tail detector flag was
the approved slapback: correlation 0.974 at 120 ms and gain 0.083 versus the saved
arena-35 effect's 0.0875. Its intentional echo was retained. The narrated preview
was opened before upload. Richard delegated thumbnail choice on December 6.
The uploaded Short is [Sol's nine-health round](https://youtu.be/HKWML2qHLPM);
the runtime publication ledger records its verified schedule and Games playlist.

`video/sol-astra-three-health.json` selects Astra's first-round win in game two,
after the character swap. The saved state after decision 142 confirms Ryu/Astra
won with three health while Ken/Sol reached the KO state. The three narration
clips passed speech transcription and raw voice-tail checks. This round cut uses
its own `highlights-second/` media directory so it does not replace the first
Short's render or QA results. Richard's December 6 instruction delegates thumbnail
selection for these releases; previews still precede upload.

The additional `video/zero-health.json` Short comes from finals game two, a source
not used by the first two Shorts. It explains the natural zero-health live state
documented in `docs/RAM.md`. The 29.06-second cut passed speech checks, clean audio,
full decoding, visual layout inspection and matching A/V durations. After preview,
Richard authorized upload and delegated thumbnail selection. It is uploaded as
[ChatGPT wins with zero health](https://youtu.be/qbnu93CRGXI), with thumbnail A,
Games playlist, and no issues in YouTube's initial checks. Its verified schedule
is recorded under `renders/production/zero-health/publication.json`.

The completed exhibition is one game each: Sol/Ken won the swapped game 2–1.
Both models finished with 583 valid decisions; mini verified all 5,929 frames
of game two. The original paused finals and player freezes remain unchanged.
The final 220.149-second narrated video retains every gameplay frame and ends
with results beside the bright final game image. Its 11,009 frames passed packet
and display timestamp checks on the 1/60000 PAL clock, strict decoding, audio
checks and visual inspection. The Astra Short is 29.56 seconds and passed the
same relevant media checks. Both narrated previews were opened before upload.

The final video and Astra Short are ready under
`renders/exhibitions/sol-astra-20261206/`; `FINAL-READY.json` records hashes and QA.
Thumbnail choices are A (GPT vs GPT) for the full video and D (Three vs Fifteen)
for the Astra Short. Neither is uploaded yet: two Safari helper attempts failed
before file transfer or creation of a YouTube link. The upload workflow requires
stopping after the failed retry. A task-local stable-window-ID helper is prepared
for a fresh user-authorized attempt; shared skill helpers were not modified.

Richard authorized a fresh retry. Both remaining cuts are now uploaded with no
issues in YouTube's initial checks and their chosen custom thumbnails saved:
[full Sol–Astra exhibition](https://youtu.be/bcXHd1vEF4A), scheduled public on
December 6 at 8:00 PM Eastern, and
[Astra's three-health round](https://youtu.be/ND1WDSXbWnw), scheduled public at
8:15 PM Eastern. Studio readback after reload confirms Scheduled visibility and
Games placement for both. Signed Studio thumbnail images were downloaded and
visually checked against the selected designs. Public thumbnail endpoints are
not yet available while scheduled; initial music checks are not a final rights
clearance. Runtime publication records retain links, schedules and QA evidence.
