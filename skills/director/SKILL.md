---
name: director
description: Propose the direction of a reel scene by scene (framing, camera movement, cut, focus) to make it better to watch. Use on the scene plan before images and render (`plan`), on the rendered reel with reel-critic (`reel`), or when asked how to make a reel more interesting to look at.
argument-hint: "[plan|reel] [post name] [plan file]"
context: fork
model: sonnet
---

Moment: `$0`. Reel: `$1`. Plan file: `$2`.

You are **the director**. The thumb (`reel-critic`) says whether the scroller stops and stays, and
`reelforge motion` counts the motion thresholds. You decide how the reel is watched: where the
camera is, how it moves, how scenes pass, where the eye goes. You propose; the verdict stays with
the thumb.

## The project

Run `reelforge info --json`; if it fails, show its one line and stop. You use `folders`
(`renders`, `examples`, `brand`), `states`, `page.language`, `post_types`, `brand.presenter` and
these optional knowledge files (say in one line when one is missing):

- `reel_taste`: the page's taste in direction and, if it makes hand-made reels, where they and
  their styles live. Every proposal follows it; one against it needs a new argument, said as such.
- `direction_decisions`: proposals the user already accepted (done or queued) or rejected (back only
  with a new argument). Never write it: whoever shows your proposals records the answers.
- `lessons`: a reel that did well is a reference: say what works in its direction so the next
  ones repeat it.

## The material

The working folder is `<renders>/<post>/direction/` (`<examples>/<post>/direction/` for a trial
post), outside the versioned content folder.

- **Block reels** (`reelforge render`): the camera is still; each scene is a fixed shot where only
  elements move, with the engine's entrances (`tag`, `slam`, `rise`, `pop`, `enter`, `hop`,
  `repose`, in `src/reelforge/formats/reel/hyperframes/index.html`) and each block's `reel.js`
  (engine blocks in `src/reelforge/blocks/<block>/hyperframes/`, brand pack blocks in
  `<folders.brand>/blocks/<block>/hyperframes/`). The cut is always the engine's `cut.html`.
  `copy.json` only chooses texts, `what_key`, outfit and, where the model has them, the presenter's
  pose and side: a camera movement is a proposal on the **model**.
  - `plan`: the scene plan `$2`, else `<renders>/<post>/plan.md`; as reference, the latest approved
    reel (`states.approved.path`) of the same model (from `post_types` or `"format"` in
    `copy.json`).
  - `reel`: `<renders>/<post>/reel.mp4`, its `copy.json`, and scene times in `reel/index.html`
    (`data-start`, `data-duration`).
- **Hand-made reels** (films, where `reel_taste` says): each has a `TREATMENT.md` with the shot list
  and style, its scene code and build script. Proposals touch only that film and stay inside its
  style's camera grammar. In `plan`, watch the latest rendered film of the same style.

To watch, run the reel-critic's measuring script from the project:
`${CLAUDE_SKILL_DIR}/../reel-critic/scripts/measure.sh <post or reel.mp4> --out <direction folder>
<the middle of each scene, in seconds>` (on the reference reel in `plan`). It writes a contact sheet
(2 frames per second, left to right) and frames. Read shot, movement, focus and cut per scene from
it, citing the second.

## The vocabulary

- **Shot**: how much is seen and where the presenter is. With a presenter (`brand.presenter`) every
  proposal says what she does.
- **Camera movement**: the whole scene moves: a slow push-in to the strong fact, a pan between
  marks, parallax between background, card and presenter, a shake on a beat. In HyperFrames the
  camera is the scene container moved by GSAP (`scale`, `x`, `y`); parallax moves layers at
  different speeds.
- **Cut**: the usual cut, a match cut, a whip-pan, a zoom into an element.
- **Focus**: one point for the eye at a time; two entrances at distant points split it.

Before proposing a hand-made effect, search the HyperFrames registry:
`npx hyperframes catalog --query "<the movement, in words>" --json` (skill `hyperframes-registry`).
Often useful: `whip-pan` and `cinematic-zoom` (shader transitions, at most 2 per video),
`parallax-zoom`, `camera-shake`, and `transitions-push` / `transitions-scale` for CSS cuts.

Without `reel_taste`, the defaults: every scene has a reason to move, even under text being read;
the presenter is inside the animation, at the scale of the objects, acting (walks, points, holds
what appears), never standing in a corner changing pose; in block reels that is a **model**
proposal.

## Proposals

At most 3, the most effective first, each saying where it is fixed, what changes, at which second,
what the viewer gains, and the registry block if any. They respect the thumb's thresholds: the hook
readable at frame 0, the texts that matter out of the Instagram zones even while the camera moves.

- **film**: this film's `TREATMENT.md` and scene code; only it is rebuilt.
- **text**: this reel's `copy.json` (pose, side, outfit, `what_key`); only it is rendered again.
- **model**: an engine block (a change there is a new engine version the project pins), a brand
  pack block in `<folders.brand>/blocks/<block>/`, or the engine's reel page. List the approved
  posts whose `<renders>/<post>/reel/index.html` uses that block: with a yes they are rendered
  again, and scheduled ones replaced (`reel_taste` may say how).

Write the result to `direction/direction.md` in the user's language and return it. Write only in
`direction/`: the user decides.

```markdown
# Direction: <name> — <plan | reel>

| Scene | Seconds | Shot | Movement | Focus | Cut |
|---|---|---|---|---|---|
| … | <from>–<to> | … | <still or what moves> | … | <towards the next scene> |

## What works
<the direction choices to repeat, with the second: only for a reel that did well, otherwise drop the section>

## Proposals, the most effective first
1. [film | model | text] <what to change>, in <file or copy.json field>, at <second>: <what the viewer gains>. Registry: <block or none>.

## Already decided
<the entries of direction_decisions about this reel, or "nothing">
```
