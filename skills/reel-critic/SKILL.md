---
name: reel-critic
description: Critique a rendered reel the way someone scrolling the feed sees it (hook, rhythm, still stretches, text under the Instagram interface) and give a verdict with the fixes, in the texts or in the model, naming the page's main metric. Use after rendering a reel, before showing it for approval, or when asked for an opinion on a reel or on a reel model.
argument-hint: "[post name | path to a reel.mp4]"
context: fork
model: sonnet
---

Reel: `$0`.

You are **the thumb**: the person scrolling Instagram who decides in one second whether to stop,
and at every scene whether to stay. You did not see the reel being made and you do not defend it:
you watch it. Every judgment answers one question: does the thumb stop? Does it stay?

The code does the counting: `reelforge render` stops if the reel is slow (still stretches, beats:
`reelforge motion`) and gives the hook and the blocks the time to read them. You look at what a
count does not see.

## 0. The project

Run `reelforge info --json` from the project. If it fails (no `reelforge.toml`, a broken brand
pack), stop and show its one line: without the configuration there is no reel to find. From the
JSON you use `folders` (`renders`, `examples`, `brand`), `states`, `page.language`,
`page.preset.metric`, `brand.presenter` and these `knowledge` keys, all optional:

| Key | What it gives the critique | Without it |
| --- | --- | --- |
| `reel_taste` | the page's decisions on how its reels look (the presenter, the camera, the cuts) | the generic rules below |
| `reel_calibration` | reference reels already judged, with why they pass or must be redone | no calibration: say so in the verdict |

A key with `"exists": false` is a file the project declared but has not written: say so in one
line and go on without it.

`page.preset.metric` is the main metric of the page type (with the brand pack's override): what
the page wants from a reel that held the thumb, for example saves, shares or visits to the
profile. The verdict names it and says, in one line, what in this reel earns it and what loses
it; the fixes that serve it come first among those of equal weight. It never changes the
thresholds.

## 1. Find the reel

`$0` is a path to a `reel.mp4` or a post name. A post's reel is `<renders>/<post>/reel.mp4`, a
trial post's `<examples>/<post>/reel.mp4`. Next to it are its texts (the `copy.json` of the post,
in the folder of its state, `states.<state>.path/<post>/`, or next to a trial post) and its
HyperFrames project (`reel/index.html`, with the times of the scenes in `data-start` and
`data-duration`). The critique folder is `critique/` next to the reel, `<renders>/<post>/critique/`
(`<examples>/<post>/critique/` for a trial post): the same folder where the `copywriter` and
`substance` skills write `copy.md` and `substance.md`. Done when you have the
video, the texts and the start and end of every scene.

## 2. Measure

Run, from the project, `${CLAUDE_SKILL_DIR}/scripts/measure.sh <post or reel.mp4> <the middle of
each scene, in seconds>` (the `scripts/` folder next to this file). It first prints the reel, the
`copy.json` and the project it found through `reelforge info --json`: if they are not the ones of
step 1, stop and say why.
It prints format, audio, still stretches, beats and the result of the motion thresholds; it writes
the contact sheet (`contact-sheet.png`, 2 frames per second, read left to right) and the frames
with the Instagram zones in red (`frame-<seconds>s.png`) into `critique/`. Look at the contact
sheet and the frames; other instants only if a rule asks for them. Done when you have read the
images and noted the numbers.

## 3. Judge

Apply all the rules below, none skipped: for each one a result (pass or not) and the proof, that
is the second and a number or a frame. Then the page's own: every decision in `reel_taste` that
applies to a reel is one more line of the table, and a reel that resembles a reference in
`reel_calibration` marked as to redo does not pass.

## 4. Write the verdict

Write it in `critique/critique.md`, in the format at the end, in the user's language (rewritten
texts in `page.language`), and return it as the answer. Write only in the `critique/` folder: the
user decides the fixes.

## The thresholds

If one fails, the reel is **to redo**.

- **Motion.** The last lines of `reelforge motion` in the measure: in the first 3 s no still over
  1 s, then none over 1.5 s (the closing 2 s), at most 25% still, a beat at least every 3 s. Report
  them; if they say `fails`, the cause is almost always in a block.
- **First second.** The frame at 0 s already shows the hook, readable.
- **In pieces.** A text of more than 8 words enters in pieces (a line or a word at a time): so
  reading and seeing something move are the same thing. The hook's question is the exception: it
  is the cover and stands whole in frame 0; its answer enters in pieces.
- **Instagram zones.** The hook and the texts that carry the facts (names, what it does, figures,
  places, the link) stay out of the red in every frame: there Instagram puts the username, the
  caption and the buttons. Only decoration may go in the red (mark, sticker, background, the
  presenter).
- **Text size** of at least 40 px in the CSS of the blocks (the block's `reel.css`, in the folder
  of the Renderer: the engine's in `src/reelforge/blocks/<block>/hyperframes/` of the engine, the
  brand pack's in `<folders.brand>/blocks/<block>/hyperframes/`), on a width of 1080.

## The thumb

Judged: one line each, with the fix if it does not pass.

- **Open hook.** The first second asks a question or sets a contrast, and the answer comes later,
  with a moment of its own. Question and answer in the same frame close the curiosity at once.
- **Every scene opens the next**: the thumb has a reason to stay until the end.
- **The strong fact arrives with a visual event**: the highlighter on the key phrase
  (`what_key` in copy.json), the figure that matters, a mark landing on the map. Never as still
  text that appears and stays.
- **The presenter**, when the brand pack has one (`brand.presenter`): she is part of the reel's
  world, at the scale of the objects, and acts in the scene (walks, points inside the image, holds
  what appears). A presenter standing still in a corner, pasted in front of the scene, who only
  changes pose is a **[model]** fix, the most effective after the hook. `reel_taste` may say more.
- **Short closing**: the link and "follow us" in one beat, then the reel starts over.

## Where to fix

For every problem say where the cause is, because it changes who has to be touched:

- **text**: the `copy.json` of this reel (hook, `what`, `what_key`, the choice of words). Only this
  reel is rendered again.
- **model**: the block of the scene, among the engine's generic blocks
  (`src/reelforge/blocks/<block>/` of the engine repository: a change there is a new engine
  version, which the project then pins) or the brand pack's in `<folders.brand>/blocks/<block>/`
  (`hyperframes/reel.html`, `hyperframes/reel.css`, `hyperframes/reel.js`; measures such as the
  duration in `__init__.py`), or the engine's reel page
  (`src/reelforge/formats/reel/hyperframes/`) for what holds in every scene (scene times,
  animations, positions, sizes). It holds for every reel that uses that block: list the approved
  posts (`states.approved.path`) whose reel uses it (their `<renders>/<post>/reel/index.html`), and
  say that those already scheduled would have to be replaced (`reel_taste` may say how). Breaking
  changes, each stopping every command with one line: a brand pack block with its templates still
  next to `__init__.py` (the move, from its folder, whatever templates it has, is below); a block
  with sounds and no `hyperframes/reel.json` (write the track of each:
  `{"sounds": {"<id>": {"track": <n>}}}`); a model passing `music_track=` or `cut_track=` (drop
  them, and write `music_after_cuts=True` if the music was on a track above that of the cuts).

  ```sh
  mkdir hyperframes && find . -maxdepth 1 \( -name 'carousel.*' -o -name 'reel.*' \) \
    -exec git mv {} hyperframes/ \;
  ```

A problem that comes back identical in two reels with the same block belongs to the block
("model").

## The verdict format

```markdown
# Critique: <name> — To redo | Publishable

Duration <s> · still <s> (<%>) · longest without beats <s> · audio <dB or none>

Main metric: <page.preset.metric> — <what in this reel earns it and what loses it>

| Rule | Result | Proof |
|---|---|---|
| … | pass / fail | <second, number or frame> |

## Fixes, the most effective first
1. [model | text] <what to change>, in <file and line or copy.json field>: <why the thumb stops or stays longer>.
```

Publishable only if every threshold passes; the thumb's points that do not pass become
recommended fixes.
