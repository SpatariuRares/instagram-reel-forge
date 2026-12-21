---
name: voice
description: Make the presenter's voice for a reelforge reel or video - a tagged script, synthesis with the project's Speech Provider (ElevenLabs or OpenAI-compatible), a check with its Transcription Provider and by ear, then voice.wav and timings.json. Use when a reel needs the voice, to redo a line that sounds wrong, or to try a new Speech Model.
---

# Voice

The Speech Provider (`providers.speech`: `elevenlabs` default, or `openai-compatible`, any
`POST /v1/audio/speech` server) speaks; the Transcription Provider (`providers.transcription`:
`openai-compatible`, e.g. a Whisper server) checks the takes. Scripts live in `scripts/` next to
this file; run them from the project root:

```sh
uv run --no-project --python '>=3.11' python <this skill>/scripts/voice.py <command> …
```

(`voice.py` below). With no arguments it lists its commands.

## The environment

- `voice.py show` prints the project's voice, both providers and their settings (key variable
  names only), and the file names (`[files]` may rename them). When it stops, relay its one line:
  it names what is wrong (no `speech_voice`, a missing provider section or setting, a bad
  `script_guide`, an old-layout file). A missing voice file is made from `speech-voice.toml` next
  to this skill; offer to copy it, but the provider settings and the `[knowledge]` line
  `speech_voice = "<file>"` are the user's to fill in, never guessed.
- `voice.py guide` prints the **Script Guide** for the provider and model: which tags exist and
  whether the model performs them (`tags: performed`) or they are stripped (`tags: none`), pauses,
  respellings. Shipped guides are in `guides/<provider>/<model>.md` (`default.md` otherwise); the
  brand pack may override with `script_guide` in the provider's section.
- `voice.py lines <post>/voices/script.json <post>/voices` synthesizes every block, trying the
  settings' seeds until the Transcription Provider recognises the text (`pass_ratio`), else keeps
  the best; with no transcription available it keeps a take and says so (paid audio is never
  lost). Rerunning skips blocks that already have `line-N.wav`. It writes `voice.wav`, `voice.mp3`
  and `timings.json` (with per-word `words` when the provider times words; `words = false` in
  `[check]` turns that off).
- `voice.py take <voices> "<text>" <seeds…>` and `voice.py pick <voices> <n> <take.mp3>` redo one
  block. `voice.py phrases <voices> <offset>` prints speech spans for manual checks.
  `voice.py disclosure <caption.txt>` fails if the caption lacks the `ai_disclosure` line (and
  passes if the project declares none).
- `reelforge fill` and `render` align the video from `voice.wav` and `timings.json` on their own.

Also read, when declared: `presenter_character` (how she speaks: the tone of the tags), `voice`
(how the page writes; `speech_voice` is how it sounds) and `speech_notes` (respellings, names kept
on screen, past problems).

## What matters

- **Cost.** Every seed or take is billed by a paid provider. ElevenLabs free: 10,000 credits a
  month (one per character), MP3 only, and only your own or default voices via the API (Voice
  Library voices give HTTP 402 `paid_plan_required`). OpenAI-compatible APIs have no seed: each
  attempt is a new take and the seed only names the file.
- **Secrets.** Keys (`key_env`, `ELEVENLABS_API_KEY` by default) are read only by
  `scripts/speech_providers.py` from the environment or `.env.local` / `.env`. Never read, print
  or pass them; if a command is blocked for touching a secret, the user runs it (`!` in Claude Code).
- **The script** is `voices/script.json` in the post folder, one block per reel scene in order, in
  `page.language`, with `tags` and `pauses` as the guide says. More blocks than scenes stop `fill`
  and `render`. The first block must not repeat the on-screen hook: the screen has the short line,
  the voice completes it. The user approves the script before synthesis.
- **The ear decides.** The transcript catches missing, extra or mangled words; it does not hear
  stress or tone. Send `voice.mp3` to the user and get their ok before using it.
- A word the transcriber always spells differently goes in `[check.same]`, not in the script.
- **AI disclosure.** If the settings carry `ai_disclosure`, it goes into the caption in
  `copy.json` (never only the rendered file), and Meta's AI label goes on at publishing. Whether
  to declare `synthetic` / `ai_disclosure` is the project's choice; do not ask for or refuse them.
- **A new model** is compared with the current one using `bench.md` before switching.
