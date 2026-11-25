---
tags: none
---

# Script Guide: an OpenAI-compatible speech API

No tags: the model reads the text as it is. Tags in brackets are taken out of the text before it
goes to the server, so they are never read aloud.

## Tags

- Write the script without tags. If `tags` of `script.json` carries some, the model gets the text
  without them.
- A server whose model performs tags gets the brand pack's own guide (`script_guide` in
  `[openai-compatible]` of the voice settings, with `tags: performed`).

## Pauses

- The pause after a block is in `pauses`, in seconds: 0.35 normal, 0.6–0.75 before a turn, 0 on
  the last one.
- Inside a block there is no pause tag: a longer pause is a new block.

## Respellings

- A word that comes out with the wrong stress or pronunciation is respelled (a written accent, a
  phonetic spelling) in that block only, and noted in `speech_notes` if the project has one.
- A name that never comes out right is not said: it goes on screen.
