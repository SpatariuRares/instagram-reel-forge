---
tags: none
---

# Script Guide: ElevenLabs, a model without its own guide

Only `eleven_v3` has its own guide. Another ElevenLabs model may read the expressive tags aloud
instead of performing them, so the tags are taken out of the text before it goes to the model.

## Tags

- `tags` of `script.json` may still carry them (`[excited]`, `[thoughtful]`): the user approves
  the intention, and the model gets the text without them.
- To use the tags with this model, try it first with the bench in `bench.md` (step 3 of the
  skill): if it performs them, the brand pack's own guide says so (`script_guide` in
  `[elevenlabs]` of the voice settings, with `tags: performed`).

## Pauses

- The pause after a block is in `pauses`, in seconds: 0.35 normal, 0.6–0.75 before a turn, 0 on
  the last one.
- Inside a block there is no pause tag: a longer pause is a new block.

## Respellings

- A word that comes out with the wrong stress or pronunciation is respelled (a written accent, a
  phonetic spelling) in that block only, and noted in `speech_notes` if the project has one.
- A name that never comes out right is not said: it goes on screen.
