---
tags: performed
---

# Script Guide: ElevenLabs, a model without its own guide

Only `eleven_v3` has its own guide. The `tags` text of `script.json` goes to the model as it is,
but a model other than `eleven_v3` may read the expressive tags aloud instead of performing them.

## Tags

- **Warning:** the tags (`[excited]`, `[thoughtful]`) may be read aloud. Listen to the first take
  of every block, and check what the Transcription Provider hears: a tag said as a word is a
  take to redo.
- Before a whole script with tags, try the model with the bench in `bench.md` (step 3 of the
  skill). If it reads them, the brand pack's own guide takes them out (`script_guide` in
  `[elevenlabs]` of the voice settings, with `tags: none`): the user still approves the intention
  in `tags`, and the model gets the text without them.

## Pauses

- The pause after a block is in `pauses`, in seconds: 0.35 normal, 0.6–0.75 before a turn, 0 on
  the last one.
- Inside a block there is no pause tag: a longer pause is a new block.

## Respellings

- A word that comes out with the wrong stress or pronunciation is respelled (a written accent, a
  phonetic spelling) in that block only, and noted in `speech_notes` if the project has one.
- A name that never comes out right is not said: it goes on screen.
