# Test bench for a new voice model

How to compare a new speech model (or a new voice) with the one in use, before switching. The
sentences belong to the project: the file of the `speech_bench` key of `[knowledge]`, one
sentence per line, each with a code (A1, B3…) so results can be compared across models. Without
that file, build one from the approved reels, with the groups below, and offer to save it.

## The groups

- **A. Every reel's lines**: the hook and the closing that come back in every reel. They must
  sound right every time, not once in three.
- **B. The start of the sentence**: each sentence generated alone, as a first block. The first
  word must be heard whole (some models drop it).
- **C. Stress**: words with an ambiguous stress the model gets wrong without a written accent.
  Given only in the plain spelling: the ear decides, the Transcription Provider does not hear
  stress.
- **D. Foreign words in the page's language**: roles and names said the foreign way, with the
  cadence of the sentence and without a change of voice.
- **E. Proper names**: companies, places, channels; compared with how the company says it, if it
  has a video of its own. A name that never works stays on screen only.
- **F. Numbers and acronyms**: first spelled out (as in the scripts), then in digits: a model that
  reads digits well saves a step.
- **G. Tone**: the same words with the tags in brackets (or instructions). A model that reads the
  tags aloud is noted, and tried without.
- **H. A whole reel**: about 25 seconds in one generation if the model allows it, otherwise in
  blocks as in the script: timbre, speed, volume and pauses must hold.

Where the bench has a "plain" version next to a respelled one (written accents, phonetic
spelling), try both: a model that says both right no longer needs the respelling.

## How

1. **Reference**: every sentence with the current model,
   `voice.py take <folder> "<text>" 11 23 31`, keeping the best variant.
2. **Candidate**: the same sentences, three seeds or three generations each: a model that works
   once in three does not pass. A model that clones gets only a **synthetic** sample (another
   model's voice, with its licence), never the voice of a real person.
3. **Scorecard**: a mark from 1 to 5 per group, next to the current model's, plus "sounds like
   the presenter" and "right at the first seed, out of three".

## Constraints that are not traded

- A licence that allows commercial use.
- No voice of a real person, cloned or sampled.
- Cost per sentence and where the texts go (a service sends the scripts out).
- Called from a script, like `scripts/speech_providers.py`, with no manual steps.
