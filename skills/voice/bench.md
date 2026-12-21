# Test bench for a new voice model

Compare a new speech model (or voice) with the current one before switching. The sentences are
the project's: the `speech_bench` file of `[knowledge]`, one sentence per line, each with a code
(A1, B3…) so results compare across models. Without it, build one from approved reels covering the
groups below and offer to save it.

## The groups

- **A. Recurring lines**: the hook and closing every reel repeats; they must work every time.
- **B. Sentence starts**: each sentence alone as a first block; some models drop the first word.
- **C. Stress**: ambiguous-stress words in plain spelling only; the ear judges, the transcriber
  cannot.
- **D. Foreign words** in the page's language, with the sentence's cadence and no voice change.
- **E. Proper names**, against how the company says them. A name that never works stays on screen.
- **F. Numbers and acronyms**, spelled out and as digits.
- **G. Tone**: the same words with tags; note a model that reads tags aloud and retry without.
- **H. A whole reel** (~25 s) in one generation if possible, else in blocks: timbre, speed,
  volume and pauses must hold.

Where a respelled variant exists, try the plain one too: a model that gets both no longer needs it.

## How

Run every sentence with the current model (`voice.py take <folder> "<text>" 11 23 31`, keep the
best), then the candidate with three seeds or generations each: right once in three does not
pass. Score 1-5 per group beside the current model, plus "sounds like the presenter" and "right at
the first seed, out of three". A cloning model gets only a synthetic sample, never a real
person's voice.

## Not traded

A licence allowing commercial use; no real person's voice, cloned or sampled; known cost per
sentence and where the scripts are sent; callable from a script like `scripts/speech_providers.py`
with no manual steps.
