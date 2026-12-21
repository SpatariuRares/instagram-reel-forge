---
name: init-presenter
description: Set up a reelforge page's presenter step by step and resume where it stopped - character, prompts and `[presenter]`, base outfit sheet (or `reelforge import-mascot`), expressions, guide, talking poses, voice. A status script reports each step. Use when a page has no presenter yet, to continue a half-made one, add an outfit, or ask where she stands.
argument-hint: "[status]"
---

# Init presenter

Request: `$ARGUMENTS`. With `status` (or "where is the presenter?"), run the status script, show
its lines and stop. Run every command from the project root.

## The environment

`reelforge info --json` gives `root`, `folders.brand`, `page.language`, `providers`, `brand.file`,
`brand.presenter` and `knowledge`. If it fails, show its one line and stop (configuration is the
`init` skill's job).

The status script drives this skill:

```sh
python3 <this skill's folder>/scripts/presenter_status.py <root> --json
```

It returns `{"complete", "next", "steps": [{"step", "status", "reason"}]}` for the steps
`character`, `presenter`, `base-outfit`, `expressions`, `guide`, `talking`, `voice`, each `done`,
`missing` or `broken` with a reason (its docstring says what "done" means for each). Exit 0
complete, 1 a step pending, 2 the project cannot be read (show stderr and stop). Show the owner a
short list, work on `next` (fix a `broken` step by changing only what its reason names), and rerun
the script after each step so the owner can stop and resume anytime.

The tools that make each piece: `reelforge image sheets <draft> <prompt.txt> [<reference>]`
(prints the draft, `<presenter folder>/bozze/fogli/<draft>.png`), the cutters `reelforge outfit`,
`reelforge expressions`, `reelforge mouths`, `reelforge eyelids`, `reelforge import-mascot`, and
the `voice` skill's scripts. Never draw or cut an image another way.

## Rules

- Talk to the owner in their language, **one question at a time**. Write knowledge files in the
  language the project already uses for them (else `page.language`); prompts are in English.
- Before each image generation, say it uses Image Provider credits and wait for the yes. At most
  three images in parallel. The import draws nothing: no Image Provider credits, so no credit
  prompt before it.
- Never overwrite an approved sheet, a cut pose or an existing knowledge file. A done step is
  redone only when the owner asks, and only what they name. A sheet already kept in an outfit
  folder (`foglio.*`, `espressioni-<n>.*`, `mouth-sheet-<pose>.*`, `eyelid-sheet-<pose>.*`) is cut
  again, never redrawn.
- The presenter must stay the same person: every sheet after the first is drawn with a reference.
- Edit only `[presenter]`, `[presenter.talking]` and `[knowledge]` of `brand.toml`, keeping every
  other line and comment, and run `reelforge info --json` after each edit (fix it if it fails).
  Knowledge files go in the folder of the other knowledge files (else `<brand>/knowledge/`),
  declared with paths relative to `root`.
- Never read, print or pass an API key.

## Drawing a sheet

Every sheet here (outfit, expressions, mouths, eyelids) is drawn directly with `reelforge image
sheets`, not through the `images` skill (which always attaches `foglio.webp`, wrong for the first
and the talking sheets). Copy the sheet's section of `presenter_prompts` to a scratch file, draw,
show the draft. If the owner wants changes, correct the section in `presenter_prompts`, mention the
credits again and redraw. Cut only after a yes; if the cutter stops (empty cell, head not found),
show its line and redraw.

| Sheet | Draft name | Reference | Cut |
| --- | --- | --- | --- |
| the base outfit, the first time | `<base outfit>` | none | `reelforge outfit <sheet> <base outfit>` |
| another outfit | `<outfit>` | the base sheet | `reelforge outfit <sheet> <outfit>` |
| expression sheet `<n>` | `<base outfit>-expressions-<n>` | the base sheet | `reelforge expressions <sheet> <base outfit> <n>` |
| mouths of a talking pose | `mouths-<pose>` | `<presenter folder>/<base outfit>/<pose>.png` | `reelforge mouths <sheet> <base outfit> <pose>` |
| eyelids of a talking pose | `eyelids-<pose>` | `<presenter folder>/<base outfit>/<pose>.png` | `reelforge eyelids <sheet> <base outfit> <pose>` |

The base sheet is the `foglio.*` that `reelforge outfit` kept in the base outfit folder; take its
real name with `ls`, never guess the extension. An imported outfit has no base sheet: use one of
its pose PNGs as reference instead.

The cutters need the engine's extra `outfit` (numpy, Pillow); `reelforge outfit` also needs
`magick` and `uvx`. Check once before the first paid sheet:

```sh
command -v magick uvx && "$(sed -n '1s/^#!//p' "$(command -v reelforge)")" -c 'import numpy, PIL'
```

(the second half runs the Python of the `reelforge` launcher; if its first line is `#!/bin/sh`, use
the path on its `exec` line). If numpy or Pillow is missing, the install line is
`uv tool install --force "instagram-reel-forge[outfit] @ git+https://github.com/SpatariuRares/instagram-reel-forge@<plugin version>"`.
Draw nothing until it passes.

## 2. Step `character`

Ask her name and role on the page, her character (a few traits, what she never does), how she
speaks, and her look (drawing style, palette, the traits that must never change). Write
`presenter_character` with sections for look, character and speech, in the owner's words, and
declare it.

## 3. Step `presenter`

Ask the base outfit name (default `base`) and what she wears, and six pose names (offer `present`,
`hello`, `explain`, `point`, `think`, `celebrate`; existing `poses` are kept unless changed). Write
the base sheet prompt into `presenter_prompts` under the outfit's heading: "A character sheet of the
same character, 3×2 grid, six full-body poses, one per cell, in this order: <pose: gesture>, ….
<look and clothes from `presenter_character` and the outfit>. Flat 2D style, bold clean outlines,
pure white #FFFFFF background, wide white gutters, no text, no shadows on the ground." Declare it,
then write `[presenter]`: `folder` (default `<brand folder>/presenter`), `base_outfit`, `poses` in
sheet order; keep `[presenter.roles]`, each role on an existing pose. `brand.presenter` must
become true.

## 4. Step `base-outfit`

First ask whether the owner already has a **Talking Explainer mascot** of her (a folder with
`poses/`, `mouths/`, `mouth-fit.json`, `blink-fit.json`). If not, run the dependency check, then
draw, approve and cut the base sheet without a reference.

### Importing a mascot

The import needs only numpy and Pillow (the second half of the check). Ask for the folder and run
`reelforge import-mascot <mascot folder> <base outfit>` with no credit prompt. It copies poses and
mouths, derives eyelids, writes fit files and prints what each pose became plus a TOML block after
`# paste into brand.toml`. Show the owner those lines and the poses. If it stops on an existing
outfit folder, leave it: rerun with `--force` only when the owner asks. Other stops (a missing pose,
patch or fit entry) are the owner's to fix.

Write `[presenter]` and `[presenter.talking]` from the values it prints, never edited by hand: in
`[presenter]` replace `poses` and, when printed, `expressions`, keeping `folder` and `base_outfit`
and keeping each `[presenter.roles]` role on a remaining pose (ask about a role whose pose is gone);
in `[presenter.talking]` write the printed `<base outfit>` line, keeping the poses of other outfits
already there (none printed: write none).

So no base sheet, no expression sheet, no mouth or eyelid sheet is drawn for what the import made:
the status shows those steps done. The character, the prompts, the guide and the voice are still
made as for a drawn presenter.

## 5. Steps `expressions` and `guide`

**Expressions** come after `base-outfit` is done, drawn from the base sheet. Ask which faces the
posts need; a sheet holds six half-length expressions, 3×2, and `[presenter]` takes one to four
sheets, names distinct from the poses. Existing sheets are kept; a new one is appended. Write the
prompt under `Expressions <n>`: "A character sheet of the same character as the reference, in the
<base outfit> outfit, 3×2 grid, six half-length portraits, one per cell, in this order:
<expression: what the face does>, …. Same face, hair and clothes as the reference. Flat 2D style,
bold clean outlines, pure white #FFFFFF background, wide white gutters, no text." Add the list to
`expressions` in prompt order (the cutter cuts by number and order), then draw and cut.

**Guide**: write `presenter_guide` with a section per outfit (what she wears, when it fits), a line
per pose and per expression (the moment or reaction it suits, with its role if any), using every
name exactly as in `[presenter]`. Propose the "when" lines yourself and let the owner correct them
in one pass. An existing guide is never rewritten: offer to add only what it does not name yet.

## 6. Step `talking`

Talking poses get mouths (4×2 sheet, `reelforge mouths`) and blinks (2×1 sheet, `reelforge
eyelids`). A pose in `[presenter.talking]` without mouths in its fit file breaks every command, so
write that table **last**, with only the poses that got mouths.

Ask which base-outfit poses she speaks in (existing talking poses and those with a
`mouth-fit-<pose>.json` are kept). Poses with closed eyes or a hand on the face fit poorly; say so.
For each, write under "Talking pose <pose>" in `presenter_prompts` (README, "Prompt guidance for
the Image Provider"), with the look of `presenter_character`:

- mouths: "A 4×2 grid of the same character's head, identical size and position in every cell,
  wide white gutters, pure white #FFFFFF background, no text, no shadows. Draw the head exactly as
  in the attached pose: same angle, same tilt, same direction of the eyes (not front-facing). Cell
  1: the neutral face of the pose exactly as drawn. Keep exactly the same colors as the attached
  pose: same skin tone, same hair color, same clothes colors; do not recolor or relight anything.
  Cells 2-7 keep the neutral face and change ONLY the mouth: 2 closed (M, B, P), 3 slightly open, 4
  open (A), 5 wide with the teeth (E), 6 round (O, U), 7 top teeth on the lower lip (F, V). Cell 8
  empty."
- eyelids: "A 2×1 grid of the same character's head, identical size and position in both cells,
  wide white gutters, pure white #FFFFFF background, no text, no shadows. Draw the head exactly as
  in the attached pose: same angle, same tilt, same direction of the eyes (not front-facing). Cell
  1: the neutral face of the pose exactly as drawn, eyes open. Cell 2: the same face with ONLY the
  eyes closed, relaxed, nothing else changed. Keep exactly the same colors as the attached pose:
  same skin tone, same hair color, same clothes colors; do not recolor or relight anything. Draw
  the head small, centered in its cell, at the same scale as in a 4×2 grid, with plenty of white
  around it."

Draw both sheets per pose with the pose PNG as reference; `mouths` and `eyelids` each write into
`mouth-fit-<pose>.json` without erasing the other. When a fit fails the owner may drop the pose
instead of redrawing. Then write `<base outfit> = [<pose>, …]` in `[presenter.talking]`, keeping
other outfits' poses; a failing `reelforge info --json` names the pose to remove. A pose with mouths
but no eyelids talks without blinking, and the status keeps the step missing.

## 7. Step `voice`

Her voice is a `speech_voice` file made from the `voice` skill's `speech-voice.toml` template,
declared in `[knowledge]` **only once the owner has heard and kept it**. The test runs through
`uv run --no-project --python '>=3.11' python <this skill's folder>/scripts/hear_voice.py <voice file> show|take …`,
which runs the `voice` skill's `show` and `take` on a not-yet-declared file.

If the status names a problem in a declared voice, change only that. An undeclared file at the
target path is an earlier draft: ask before reusing or replacing it.

Ask only for the section of `providers.speech`: the voice's name; for `elevenlabs` the `voice_id`
(the owner gives it; never guess or pick one from a catalogue) and the model if not the template's;
for `openai-compatible` the address (without `/v1`), voice, model and key variable name; whether
the voice is synthetic and its AI disclosure line, or none. Copy the template into the knowledge
folder as `speech-voice.toml`, keep its comments, fill in the answers, run `hear_voice.py <file>
show`. Then, after a credit yes, one take of a short line in her way of speaking:
`hear_voice.py <voice file> take <presenter folder>/bozze/voce "<the line>" 42`; play it (`afplay`
on macOS) and ask whether to keep it. Keep: declare it. Change: edit only what the owner names and
take again. A missing key stops the take with nothing spent: name the variable, say it goes in the
environment or `.env.local`, and leave the file as an undeclared draft.

## 8. Finish

When complete or when the owner stops, show that `reelforge info --json` loads with
`brand.presenter` true, and the status lines with the next step. Another outfit later: add its
prompt to `presenter_prompts` and draw it with the base sheet as reference (table row "another
outfit").
