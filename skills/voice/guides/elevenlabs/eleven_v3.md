---
tags: performed
---

# Script Guide: ElevenLabs, eleven_v3

`eleven_v3` performs the expressive tags: it does not read them. The `tags` text of
`script.json` goes to the model as it is.

## Tags

- Give each sentence its intention in brackets, before it: `[excited]`, `[thoughtful]`,
  `[happy]`, `[warm]`. The tone of the tags comes from `presenter_character`: how the presenter
  speaks.
- `[short pause]` inside a block is a short breath between two sentences.
- What the Transcription Provider hears is compared with the text without tags: a tag never
  counts as a word heard or missing.

## Pauses

- The pause after a block is in `pauses`, in seconds: 0.35 normal, 0.6–0.75 before a turn, 0 on
  the last one.
- Inside a block, `[short pause]`.

## Respellings

- A word that comes out with the wrong stress or pronunciation is respelled (a written accent, a
  phonetic spelling) in that block only, and noted in `speech_notes` if the project has one.
- A name that never comes out right is not said: it goes on screen.
