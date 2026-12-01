---
name: voice
description: Make the presenter's voice for a reel or a video of a reelforge project (an Instagram page made with the instagram-reel-forge engine) - a script with expressive tags, synthesis with the project's Speech Provider (ElevenLabs or an OpenAI-compatible speech API) in the voice declared by the brand pack, a check with the project's Transcription Provider and by ear, then voice.wav and timings.json to align the video. Use when a reel needs the presenter's voice, to redo a line that sounds wrong, or to try a new Speech Model.
---

# Voice

The voice of a reel is made by the project's **Speech Provider** and checked by its
**Transcription Provider**. Both come from the project: `providers.speech` of `reelforge.toml`
(`elevenlabs`, the default, or `openai-compatible`, any server with `POST /v1/audio/speech`) and
`providers.transcription` (`openai-compatible`, any server with `POST /v1/audio/transcriptions`,
for example a server running Whisper); the voice belongs to the project too. The scripts are in
`scripts/` next to this file; run them from the project root with a Python of at least 3.11:

```sh
uv run --no-project --python '>=3.11' python <this skill>/scripts/voice.py <command> …
```

Below, `voice.py` stands for that line. Without arguments it prints its commands.

## 0. The project and its voice

`voice.py show` runs `reelforge info --json` and prints the voice of the project, its Speech
Provider and its Transcription Provider, each with its settings (only the names of the variables
of the keys). If it stops, relay its one line and stop:

- no `reelforge.toml` or a broken brand pack: the line of `reelforge info`;
- no voice declared: the brand pack needs `speech_voice = "<file>"` in its `[knowledge]` table,
  a TOML file made from the template `speech-voice.toml` next to this skill (the voice name, the
  section of the provider, and optionally `synthetic` and the `ai_disclosure` line). Offer to
  copy the template; the provider's settings and the `[knowledge]` line are the user's to fill
  in, never guessed;
- no section for the provider, or a setting missing from it: the settings of each provider are
  in the section of its name, `[elevenlabs]` (`voice_id`, and optionally `model`,
  `output_format`, `key_env`) or `[openai-compatible]` (`url`, `voice`, `model`, and `key_env`
  if the server wants a key); either may name the brand pack's Script Guide (`script_guide`).
  Only the section of the project's provider is required;
- a `script_guide` that does not exist, or a guide without `tags: performed` or `tags: none` in
  its front matter: the line names the file;
- a `voice_id` at the top level: a file from before the sections; it goes under `[elevenlabs]`;
- a `url`, `model` or `key_env` directly in `[check]`: a file from before the sections of the
  check; they go under `[check.<provider>]`, the section of the project's Transcription Provider
  (`providers.transcription`, `openai-compatible` by default).

The check is optional: without `[check.<provider>]`, or without its `url`, the takes are not
checked and `show` and `lines` say so; the audio is kept.

`synthetic` and `ai_disclosure` are optional: the project declares them or turns them off, see
"The voice is AI".

Read also, when `reelforge info --json` declares them and they exist: `presenter_character`
(who the presenter is and how she speaks: the tone of the tags comes from there), `voice` (the
page's voice and tone) and `speech_notes` (the project's notes on its voice: names and words
that need a respelling, what went wrong before). Without them, go on with this method.

The keys (the one the provider's `key_env` names, `ELEVENLABS_API_KEY` by default for
ElevenLabs, and the Transcription Provider's one if `key_env` in `[check.<provider>]` names it)
are read only by `scripts/speech_providers.py`, from the environment or the project's
`.env.local` / `.env`. Never read, print or pass them yourself; if a command is blocked because it
touches a secret, the user runs it (in Claude Code, with `!`).

Every seed is one attempt, and a paid provider charges each. The free plan of ElevenLabs gives
10,000 credits a month (one character, one credit) and only MP3; through the API only your own
voices and the default ones work, not those of the Voice Library (HTTP 402
`paid_plan_required`). An OpenAI-compatible API has no seed: it makes as many attempts, each a
new take, and the seed only names the take's file.

## Steps

The voices folder of a post is `voices/` in the post's folder (under the state folder of
`reelforge info --json`, `states.<state>.path/<post>/`). File names below are the defaults; the
settings' `[files]` may rename them (`voice.py show` prints them).

1. **The script** in `voices/script.json`, one block per scene of the reel, in their order, in
   `page.language`. First run `voice.py guide` and follow it: it prints the **Script Guide** of
   the Speech Provider and its model (which tags exist and whether the model performs them, how
   to write pauses and respellings). The scenes after the last block (for example the closing)
   keep the length of their block; more blocks than scenes stop `reelforge fill` and `render`:
   - `tags`: the text with the intention of each sentence, as the guide says. It is the script to
     approve and what goes to the model: as it is when the guide says `tags: performed`, without
     the tags when it says `tags: none`, so they are never read aloud.
   - `pauses`: the seconds of pause after each block, as the guide says.
   The first block and the hook on screen start together: they must not be the same sentence
   read twice (on screen the short one, in the voice the one that completes it).
   Done when every scene of the reel has its block and the user approved the script.
2. **Generate**: `voice.py lines <post>/voices/script.json <post>/voices`. Up to one attempt per
   seed of the settings (each costs credits): it keeps the first that the Transcription Provider
   recognises (`pass_ratio`, compared with the text without tags), otherwise the best. If the
   Transcription Provider does not answer (no `url` in `[check.<provider>]`, server off, no key,
   an error) it keeps the best already checked, or the first attempt, and says so, naming the
   provider: paid audio is never lost. Run again, it skips the blocks that already have
   `line-N.wav`; the Speech Provider is retried on rate limits and server errors, and every retry
   or error line starts with its name. Done when `voice.wav`, `voice.mp3`, `timings.json` exist
   and every block printed what the Transcription Provider heard. If the Transcription Provider
   times words (`openai-compatible`: `verbose_json` with word timestamps), each block of
   `timings.json` also gets its optional `words`, `[{"word", "start", "end"}]` in seconds of
   `voice.wav`, which the presenter track step uses to change pose on word starts; a provider
   that cannot time words, or does not answer, leaves them out and nothing else changes. Timing
   the words is one more call to the provider, on the whole `voice.wav`, on by default;
   `words = false` in the `[check]` table of the voice settings turns it off (the timings then
   have no `words` and the presenter's pose changes are evenly spaced).
3. **Read the transcripts** line by line: a word missing or extra, a name mangled. For each
   doubtful block: `voice.py take <post>/voices "<text>" 11 23 31`, then
   `voice.py pick <post>/voices <n> <take.mp3>` to put the good one in place.
4. **The user's ear**: send `voice.mp3` to the user and ask about stress and tone. The
   Transcription Provider does not hear stress and does not judge tone: the user decides. Done
   with their ok.
5. **Align the video**: the engine does it. `reelforge fill` and `render` read `voice.wav` and
   `timings.json` from `voices/`: each scene lasts from the start of its block to the start of the
   next, the last voiced one until the voiceover ends, and the voiceover becomes a track of the reel
   with the music lower under it. `voice.py phrases <post>/voices <offset>` remains for checks by
   hand: it prints the spans of speech (moved by the start offset of the video).
6. **The caption**: `voice.py disclosure <caption.txt>` (from `reelforge render <post> caption`,
   or the post's caption) fails if the caption does not carry the `ai_disclosure` line. Add it
   to the caption in `copy.json`, never to the rendered file only. Without `ai_disclosure` in the
   settings it prints that there is no disclosure to check and succeeds: the project turned it
   off.

## Good to know

- **Script Guides** are shipped next to this file, in `guides/<provider>/<model>.md`, with
  `guides/<provider>/default.md` for a model without its own. The front matter of a guide says
  whether the model performs the tags (`tags: performed`) or not (`tags: none`). The brand pack
  may replace the shipped guide with its own: `script_guide = "<path>"` in the provider's section
  of the voice settings, relative to the voice file; a path that does not exist stops the skill.
- **Stress and names**: the respellings are in the guide; note them in `speech_notes` if the
  project has one.
- **The Transcription Provider's spellings**: a word it always writes another way ("start-up"
  for "startup") goes in `[check.same]` of the settings, not in the script.
- **A new model** is tried with the bench in `bench.md` next to this file, against the current
  one, before switching.

## Knowledge keys of this skill

| Key | File |
| --- | --- |
| `speech_voice` | required: the voice settings, TOML, from `speech-voice.toml` |
| `speech_notes` | optional: the project's notes on its voice (respellings, names to keep on screen) |
| `speech_bench` | optional: the sentences of the bench for a new model (`bench.md`) |

`speech_voice` is not `voice`: `voice` is how the page writes, `speech_voice` is how it sounds.

## The voice is AI

The settings may declare whether the voice is synthetic (`synthetic`, made with Voice Design or
one of the provider's own voices) and how it was made (`design`); `voice.py show` prints them.
When the caption must say the voice is AI, the settings carry the `ai_disclosure` line and step 6
checks it; on publishing, turn Meta's AI label on as well. Both are the project's choice: leave
them out to turn them off, and the skill neither asks for them nor refuses the voice.
