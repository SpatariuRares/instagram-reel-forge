---
name: montage
description: Edit a reel from the author's own footage with reelforge - cuts, punch-ins, word-by-word captions, inserts anchored to words, a voice-message opener. Use when the author has filmed a talking-head reel, to cut takes, fix captions or add screenshots to a montage.
argument-hint: "<post id>"
---

# Montage

A montage reel (`"format": "montage"`, reel only) is the author's footage cut by the Engine, with
captions and inserts drawn over it. The README section "Montage footage" has every field; `reelforge
--help` has the commands. Run everything from the project root.

## The environment

- The clips live in the folder `footage` of copy.json names, relative to the project root and
  outside the post folder (for example `media/<post>/`): the delivery fingerprint hashes the post
  folder, never put gigabytes of video there.
- `reelforge montage silences <post> [--json]`: the speech ranges of each clip. Raw material for the
  cuts, it writes nothing.
- `<post>/cuts.json`: the edit, in order, `{"clip", "in", "out", "zoom", "focus"}`. `zoom` above 1
  punches in around `focus`.
- `reelforge montage assemble <post>`: footage.mp4 (1080×1920) in `<renders>/<post>/montage/` and the
  cleaned `<post>/voices/voice.wav`. Re-encodes only what changed.
- `uv run --no-project --python '>=3.11' python <this skill>/scripts/words.py <post folder>`:
  `<post>/words.json` from voice.wav with whisper-cli (see `--help`). It keeps an existing file,
  because it may hold corrections.
- `reelforge check <post>` stops on a cut outside its clip, a word ref that matches no word, a
  missing or overlapping insert, an insert `source` that is not in facts.json, and the caption rules.
  The plugin hook runs it after every edit of copy.json or facts.json.
- `reelforge render <post>`, then `reelforge deliver <post>`: reel.mp4 at -14 LUFS, cover frame at
  `cover_at`.

## Constraints

- **The author approves the edit before the render**: cuts.json, the inserts and the corrected
  words. Show the cuts as readable lines (clip, from, to, what is said) and what you dropped.
- **Captions say what was said.** Transcription gets proper names wrong (Musk heard as "Mask",
  Nvidia as "invidia"): correct words.json against the script and the facts, keeping the times.
- **Inserts show real things.** A screenshot or a figure that states a fact has its `source` in
  facts.json. Never invent or mock up a screenshot.
- The brief of the reel decides length, the number of inserts and what must stay. When there is
  no brief, ask the author.

## What usually makes a good cut

The author on camera for most of the reel. Cut false starts, retakes (keep the last good take of a
phrase), long pauses and stumbles; keep laughs, fillers and breaths that carry the voice. Cut
inside the pauses `montage silences` finds, not on words. Punch in to mark a change of beat or an
emphasis, not by rule. An insert covers the moment the author names the thing it shows. The words
of the first second are the hook: the reel starts on speech, not on silence.
