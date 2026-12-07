---
name: init-presenter
description: Set up the presenter of a reelforge page step by step and resume where it stopped - who she is and her look (`presenter_character`), the base outfit prompt (`presenter_prompts`) and the `[presenter]` table of `brand.toml`, the base outfit sheet drawn with `reelforge image sheets` and cut into one PNG per pose (or a Talking Explainer mascot the owner already has, imported with `reelforge import-mascot`), then her expressions, her guide, her talking poses with mouths and eyelids, and her voice. A status script says which steps are done, missing or broken. Use when a page has no presenter yet (the `to do:` line of `init`), when the owner wants to continue a half-made presenter, add an outfit, or asks where the presenter stands.
argument-hint: "[status]"
---

# Init presenter

Request: `$ARGUMENTS`. With `status` (or a question such as "where is the presenter?"), only run
the status script (section 1), show its lines and stop. Run every command from the project root.

This skill drives the tools that already make each piece (`reelforge image sheets`,
`reelforge outfit`, `reelforge import-mascot`, the `voice` skill's scripts and the others named in
each step); it never
redraws or cuts an image another way. Talk to the owner in
their language, **one question at a time**, waiting for each answer. Write the knowledge files in
the language the project already uses for them (the language of its other knowledge files, else
`page.language`); prompts to the Image Provider are in English.

Every image generation spends: before each one, say that it uses Image Provider credits (the
ChatGPT subscription quota with `codex`, the server's credits or time with `openai-compatible`)
and wait for the owner's yes. At most three images in parallel, as the `images` skill says.
The import draws nothing: no Image Provider credits, so no credit prompt before it.

Never overwrite an approved sheet, a cut pose or an existing knowledge file: a step already done is
skipped unless the owner asks to redo it, and then only what they name is redone.

## Drawing a sheet

Every sheet of this skill (an outfit, an expression sheet, the mouths and the eyelids of a talking
pose) is drawn, approved and cut the same way, with the `reelforge image sheets` command spelled
out below. Not through the `images` skill: its sheet step always attaches
`<presenter folder>/<base_outfit>/foglio.webp`, which the first sheet does not have yet, which
`reelforge outfit` keeps as `foglio.<the draft's extension>`, and which a talking sheet must not
get.

1. **Prompt.** Copy the sheet's section of `presenter_prompts` into a file in the session's
   scratch folder, `<prompt.txt>`.
2. **Draw.** Say that the sheet uses Image Provider credits and wait for the yes, then run

   ```sh
   reelforge image sheets <draft name> <prompt.txt> [<reference>]
   ```

   with the draft name and the reference of the table below. It prints the draft it wrote,
   `<presenter folder>/bozze/fogli/<draft name>.png`.
3. **Approve.** Show the owner the draft. If they do not like it, ask what to change, correct the
   section in `presenter_prompts` (say what changed), say again that a redraw uses credits, and
   draw again from step 1: the redraw replaces the draft. Nothing is cut before a yes.
4. **Cut.** On the yes, run the cut command of the table with the draft as `<sheet>`. If it stops
   (an empty cell, a head it cannot find on the pose), show its one line and redraw as in step 3.

| Sheet | Draft name | Reference | Cut |
| --- | --- | --- | --- |
| the base outfit, the first time | `<base outfit>` | none: run the command without one | `reelforge outfit <sheet> <base outfit>` |
| another outfit | `<outfit>` | the base sheet | `reelforge outfit <sheet> <outfit>` |
| expression sheet `<n>` | `<base outfit>-expressions-<n>` | the base sheet | `reelforge expressions <sheet> <base outfit> <n>` |
| mouths of a talking pose | `mouths-<pose>` | `<presenter folder>/<base outfit>/<pose>.png` | `reelforge mouths <sheet> <base outfit> <pose>` |
| eyelids of a talking pose | `eyelids-<pose>` | `<presenter folder>/<base outfit>/<pose>.png` | `reelforge eyelids <sheet> <base outfit> <pose>` |

The **base sheet** is the approved base sheet that `reelforge outfit` kept in the base outfit
folder with the extension of its draft: `<presenter folder>/<base outfit>/foglio.png` for a sheet
drawn here. Take its real name from the folder (`ls <presenter folder>/<base outfit>/foglio.*`),
never a guessed extension.

A sheet already kept in the outfit folder after its approval (`foglio.*`, `espressioni-<n>.*`,
`mouth-sheet-<pose>.*`, `eyelid-sheet-<pose>.*`) is cut again with its command, never drawn again.

An outfit imported with `reelforge import-mascot` has no base sheet: where the table takes the
base sheet as reference, attach a pose PNG of the base outfit instead.

## 0. The project

Run `reelforge info --json` from the project. If it fails (no `reelforge.toml`, a broken brand
pack), show its one line and stop; a missing configuration is the `init` skill's job. If
`reelforge` is not on PATH, say to install it at the plugin's version and stop. From the JSON keep
`root`, `folders.brand`, `page.language`, `providers` (`images`, `speech`), `brand.file`,
`brand.presenter` and `knowledge`.

## 1. Where the presenter stands

Run the status script with the project root:

```sh
python3 <this skill's folder>/scripts/presenter_status.py <root> --json
```

It checks the steps in order and gives each as `done`, `missing` or `broken`, with the reason:

| Step | Done when |
| --- | --- |
| `character` | `presenter_character` is declared in `[knowledge]` and the file exists |
| `presenter` | `presenter_prompts` is declared and exists, and `[presenter]` has `folder`, `base_outfit` and `poses` |
| `base-outfit` | the base outfit folder holds one PNG per pose |
| `expressions` | `[presenter]` declares `expressions` and the base outfit folder holds their PNGs |
| `guide` | `presenter_guide` is declared and exists |
| `talking` | `[presenter.talking]` names talking poses, each one of `presenter.poses` and with a fit file holding its mouths and eyelids |
| `voice` | `speech_voice` is declared and exists, has the voice's `name` and the section of `providers.speech` with the settings the `voice` skill needs (`voice_id` for `elevenlabs`; `url`, `voice` and `model` for `openai-compatible`), and no value is still a template placeholder (`<…>`) |

The JSON is `{"complete": bool, "next": <step or null>, "steps": [{"step", "status",
"reason"}, …]}`; exit code 0 when complete, 1 when a step is missing or broken, 2 when the project
cannot be read (its one line is on stderr: show it and stop). Without `--json` it prints one line
per step and `next: <step>` (or `complete`), for the owner.

Show the owner the steps in one short list (done, missing, broken with the reason), then continue
at `next`: offer only the steps that are not done. A `broken` step is fixed before going on: say the
reason and what you will change, and change only that. Run the script again **after each step**
and continue at its new `next`, so the owner can stop after any step and resume next time.

Writing `brand.toml` is this skill's job, not the script's: edit only `[presenter]`,
`[presenter.talking]` and `[knowledge]`, keep every other line and comment as it is, and run
`reelforge info --json` after each edit: if it fails, show its one line, put the edit right and run
it again before going on. Every file this skill writes for `[knowledge]` (the presenter's three
Markdown files and the voice) goes in the **knowledge folder**: the folder of the other knowledge
files, else `<brand>/knowledge/`; each is declared with its path relative to `root`.

## 2. Step `character`: who she is

Ask, one question at a time:

1. her **name**, and her **role** on the page (who she is to the followers);
2. her **character**: three or four traits, and what she never does;
3. her **way of speaking**: register, rhythm, recurring expressions;
4. her **look**: style of the drawing, palette (hex if the page has one), hair, build, the
   recognisable traits that must stay the same in every image.

Write `presenter_character` with a section for each answer (look, character, how she speaks), in
the owner's words, and declare it in `[knowledge]` (`presenter_character = "<path>"`). The skills
that write posts and the `images` skill read it.

## 3. Step `presenter`: the base outfit prompt and `[presenter]`

Ask, one question at a time:

1. the **name of the base outfit**, lowercase with dashes (default `base`), and what she wears in it;
2. her **poses**: six names, lowercase with dashes, the gestures she makes in the posts (offer the
   six of `init`: `present`, `hello`, `explain`, `point`, `think`, `celebrate`). A `[presenter]`
   that already has `poses` keeps them unless the owner changes them.

Write the prompt of the base outfit sheet into `presenter_prompts`, under a heading with the outfit
name, in English: "A character sheet of the same character, 3×2 grid, six full-body poses, one per
cell, in this order: <pose: gesture>, …. <look and clothes from `presenter_character` and the
outfit>. Flat 2D style, bold clean outlines, pure white #FFFFFF background, wide white gutters, no
text, no shadows on the ground." Declare it in `[knowledge]` (`presenter_prompts = "<path>"`).

Then the `[presenter]` table of `brand.toml`: `folder` (default `<brand folder>/presenter`, relative
to `root`), `base_outfit` and `poses` in the sheet's order. Keep `[presenter.roles]` if it exists,
with each role on one of the poses. Run `reelforge info --json`: `brand.presenter` must be true.

## 4. Step `base-outfit`: the base sheet and its poses

First ask whether the owner already has a **Talking Explainer mascot** of her (a folder with
`poses/`, `mouths/`, `mouth-fit.json` and `blink-fit.json`). On a yes, import it (*Importing a
mascot* below) instead of drawing; on a no, draw the base sheet as follows.

1. **The extra `outfit`.** Every cut of this skill (`reelforge outfit`, `expressions`, `mouths`,
   `eyelids`) needs the engine's extra `outfit` (numpy, Pillow), and `reelforge outfit` also
   needs `magick` and `uvx`. Check them once, before the first sheet is paid for, so no approved
   sheet waits for an install:

   ```sh
   command -v magick uvx && "$(sed -n '1s/^#!//p' "$(command -v reelforge)")" -c 'import numpy, PIL'
   ```

   The second half runs the Python that runs `reelforge` (the absolute path on the first line of
   the `reelforge` launcher; if that line is `#!/bin/sh`, an installer's wrapper for a long path,
   use the quoted path on its `exec` line instead) and imports the extra. Exit code 0: all there.
   Otherwise name what is missing: `magick` (ImageMagick) or `uvx` (uv) for the tools; for numpy
   or Pillow the install line,
   `uv tool install --force "instagram-reel-forge[outfit] @ git+https://github.com/SpatariuRares/instagram-reel-forge@<plugin version>"`.
   Stop here until the check passes: nothing is drawn without it.
2. **Draw, approve, cut** the base sheet as in *Drawing a sheet*, the first time without a
   reference: the first sheet of the presenter has no earlier sheet to keep her the same.
   `reelforge outfit` cuts one PNG per pose into `<presenter folder>/<base outfit>/` and keeps the
   sheet there as `foglio.png`. Show the poses as the `images` skill says.

An approved sheet already in the outfit folder (the status says `the sheet foglio.* is there`) is
cut, never drawn again.

### Importing a mascot

1. **The extra.** The import needs only the extra `outfit` (numpy, Pillow), not `magick` or
   `uvx`: run the second half of the check of step 1, and stop on the same install line if it
   fails.
2. **Import.** Ask for the path of the mascot folder, then run

   ```sh
   reelforge import-mascot <mascot folder> <base outfit>
   ```

   with no credit prompt: it copies the poses and their mouths, derives the eyelids, writes the
   fit files and prints what each pose became (`talking: <pose> …`, `plain: <pose> (<reason>)`),
   then the values to paste into `brand.toml`. Show the owner those lines and the poses. If it
   stops on an existing outfit folder, say so and leave the folder as it is: rerun with
   `--force` only when the owner asks to import over that outfit. On any other one-line stop (a
   missing pose PNG, mouth patch or fit entry), show it and wait for the owner to fix the mascot.
3. **Write** `[presenter]` and `[presenter.talking]` from the values it prints (the TOML after
   its `# paste into brand.toml` line), never edited by hand: in `[presenter]` replace `poses`
   and, when printed, `expressions` with the printed ones, keeping `folder` and `base_outfit`;
   keep each role of `[presenter.roles]` on one of the new poses (ask the owner for a role whose
   pose is gone); in `[presenter.talking]` write the printed `<base outfit>` line, keeping the
   poses of other outfits already there. No `[presenter.talking]` is printed when no pose talks:
   write none. Run `reelforge info --json`, as for every edit.

So no base sheet, no expression sheet, no mouth or eyelid sheet is drawn for what the import
made: the status then gives `base-outfit`, `talking` and, when it printed `expressions`,
`expressions` as done, and their sections are skipped. The character and the prompts (sections 2
and 3), the guide and the voice are still made as for a drawn presenter.

## 5. Steps `expressions` and `guide`

### Step `expressions`: her faces

Only after `base-outfit` is `done` in the status: the expression sheet is drawn from the approved
base sheet, which keeps her the same. If it is not done, go back to section 4.

1. **Choose.** Ask what faces the posts and memes need. A sheet holds six half-length
   expressions, 3×2, and `[presenter]` takes one to four sheets. Names are lowercase with dashes,
   different from the poses (offer six such as `surprised`, `smiling`, `puzzled`, `determined`,
   `laughing`, `shrug`). A `[presenter]` that already declares `expressions` keeps every sheet
   it has: a new sheet is added after them, and an existing one changes only if the owner asks.
2. **Prompt.** Write into `presenter_prompts`, under a heading `Expressions <n>` (n the sheet's
   number, from 1), in English: "A character sheet of the same character as the reference, in
   the <base outfit> outfit, 3×2 grid, six half-length portraits, one per cell, in this order:
   <expression: what the face does>, …. Same face, hair and clothes as the reference. Flat 2D
   style, bold clean outlines, pure white #FFFFFF background, wide white gutters, no text."
3. **Declare.** Add the sheet to `expressions` in `[presenter]`, a list of sheets
   (`expressions = [["surprised", …]]`), in the prompt's order: `reelforge expressions` cuts by
   that number and order. Run `reelforge info --json`, as for every edit.
4. **Draw, approve, cut** the sheet as in *Drawing a sheet*, with the base sheet as reference:
   `reelforge expressions` cuts one PNG per expression into the base outfit folder and keeps the
   sheet there as `espressioni-<n>.png`. Show the faces as the `images` skill says.

An approved sheet already there (the status says `the sheet espressioni-<n>.* is there`) is cut,
never drawn again. The step is done when every declared expression has its PNG.

### Step `guide`: when to use what

`presenter_guide` tells the skills that write posts and pick memes which outfit, pose and
expression fits a moment. Read `[presenter]` and `presenter_character`, then write it with:

- one section per **outfit** (the base one and any other in the presenter folder): what she
  wears and when it fits (topics, tone, season);
- one line per **pose** of `poses`: the gesture, and the moment of a post it suits (opening,
  explaining, pointing at a figure, closing), with the role of `[presenter.roles]` if it has one;
- one line per **expression** of every sheet in `expressions`: the face, and the reaction it
  carries (surprise at a figure, doubt, a joke landing).

Use the names exactly as in `[presenter]`, and name every one of them: check the list before
saving. Propose the "when to use" lines yourself from the character and the page, and let the
owner correct them in one pass. Declare it in `[knowledge]` (`presenter_guide = "<path>"`).

An existing `presenter_guide` is never rewritten: offer to add the lines of what it does not name
yet (a new outfit, a new expression sheet), and write them only on the owner's yes.

## 6. Step `talking`

The talking poses get mouths for the lip sync (`reelforge mouths`, from a 4×2 mouth sheet) and
blinks (`reelforge eyelids`, from a 2×1 eyelid sheet). A pose named in `[presenter.talking]`
without its fit file, or with no mouths in it, stops every command, so `[presenter.talking]` is
written **last**, with only the poses that got their mouths.

1. **The extra.** If this session has not run the check of section 4 (step 1) yet, run it now,
   before any sheet is drawn.
2. **The poses.** Ask which **4-5 poses of the base outfit** she speaks in (offer `explain`,
   `present`, `point`, `hello` or their names in `presenter.poses`). The poses already in
   `[presenter.talking]`, and those with a `mouth-fit-<pose>.json` in the base outfit folder, are
   kept and offered as chosen. Leave out a pose with the eyes closed or a hand on the face: its
   sheets do not fit (match around 0.5), say so if the user names one.
3. **The prompts.** For each chosen pose, write into `presenter_prompts`, under a heading
   "Talking pose <pose>", the two sheet prompts of the engine's guidance (README, "Prompt guidance
   for the Image Provider"), in English, with the look of `presenter_character`:
   - mouth sheet: "A 4×2 grid of the same character's head, identical size and position in
     every cell, wide white gutters, pure white #FFFFFF background, no text, no shadows. Draw
     the head exactly as in the attached pose: same angle, same tilt, same direction of the
     eyes (not front-facing). Cell 1: the neutral face of the pose exactly as drawn. Keep
     exactly the same colors as the attached pose: same skin tone, same hair color, same
     clothes colors; do not recolor or relight anything. Cells 2-7 keep the neutral face and
     change ONLY the mouth: 2 closed (M, B, P), 3 slightly open, 4 open (A), 5 wide with
     the teeth (E), 6 round (O, U), 7 top teeth on the lower lip (F, V). Cell 8 empty."
   - eyelid sheet: "A 2×1 grid of the same character's head, identical size and position in
     both cells, wide white gutters, pure white #FFFFFF background, no text, no shadows. Draw
     the head exactly as in the attached pose: same angle, same tilt, same direction of the
     eyes (not front-facing). Cell 1: the neutral face of the pose exactly as drawn, eyes
     open. Cell 2: the same face with ONLY the eyes closed, relaxed, nothing else changed.
     Keep exactly the same colors as the attached pose: same skin tone, same hair color, same
     clothes colors; do not recolor or relight anything. Draw the head small, centered in its
     cell, at the same scale as in a 4×2 grid, with plenty of white around it."

   A section already there is kept; the headings also tell the next session which poses were
   chosen.
4. **Draw, approve, fit.** Two sheets per pose, the mouths and the eyelids, each as in *Drawing a
   sheet*, with the pose PNG as reference. The cut commands, `reelforge mouths` then
   `reelforge eyelids`, each write into the fit file `mouth-fit-<pose>.json` and keep what the
   other wrote; the sheets stay in the outfit folder as `mouth-sheet-<pose>.png` and
   `eyelid-sheet-<pose>.png`. When a fit stops, the owner may also **drop** the pose instead of
   redrawing; the other poses go on either way.
5. **`[presenter.talking]`.** Write `<base outfit> = [<pose>, …]` with only the poses whose fit
   file has mouths, in the order chosen, keeping the poses of other outfits already there. Run
   `reelforge info --json`: it must load the Brand pack (on a failure, its one line names the pose
   to take out). A pose with mouths but no eyelids loads and talks without blinking; the status
   keeps the step missing until its eyelid sheet is fitted.

What exists is kept: a pose whose fit file already has mouths and eyelids is skipped, and a sheet
already kept for it is fitted again, never drawn again (*Drawing a sheet*). A pose is redrawn only
when the owner asks to redo it, and then only the sheet they name.

## 7. Step `voice`

Her voice is a `speech_voice` file, the voice settings of the `voice` skill, made from its
template `speech-voice.toml` (in the `voice` skill's folder, next to this skill's). This step writes
it, lets the owner hear her, and declares it in `[knowledge]` **only when the owner keeps her
voice**: a session stopped before that leaves the step `missing`, never `done` unheard. The test
line is made by this skill's `hear_voice.py`, which runs the `show` and `take` commands of the
`voice` skill's `voice.py` on a voice file not declared yet, never another call:
`uv run --no-project --python '>=3.11' python <this skill's folder>/scripts/hear_voice.py <voice file> show|take …`
(below, `hear_voice.py`).

**An existing voice.** If `speech_voice` is declared and the status says `broken` or `missing`
for it, read the reason and change only what it names (the section of `providers.speech`, a
setting still the template's, a missing `name`), after telling the owner what you will change.
If `speech_voice` is not declared but a file is already at the path you would write, it is the
draft of an earlier session: ask before starting from it or writing over it. A voice that is
`done` is never rewritten unless the owner asks.

1. **Ask**, one question at a time, only for the section of `providers.speech` (`elevenlabs`
   unless the project says otherwise):
   - the **name** of the voice, as the provider shows it;
   - `elevenlabs`: the `voice_id` (My Voices in ElevenLabs, or the API), and the **model** if
     not the template's (`eleven_v3` performs the tags);
   - `openai-compatible`: the server's **address** (without `/v1`), the **voice** on the server and
     the **speech model**, and whether the server wants a key (the name of its variable);
   - whether the voice is **synthetic**, and the **AI disclosure line** the captions must carry,
     or none (the project's choice: leave them out to turn them off).

   The owner gives the `voice_id`; never guess one or pick one from the provider's catalogue.
2. **Write** the file, not declared yet: copy the template into the knowledge folder (section 1)
   as `speech-voice.toml`, keep its comments, put the answers in `name`, `synthetic`,
   `ai_disclosure` and `design` (removing those the owner turned off) and in the section of
   `providers.speech`. The other provider's section stays as the template has it. Then
   `hear_voice.py <voice file> show`: it prints the voice and the name of the key's variable; if
   it stops, show its one line, fix the file and run it again.
3. **Hear her.** Say that the test line uses the Speech Provider's credits (ElevenLabs charges one
   credit a character; a server of the owner's may be free) and wait for a yes. Then one take, one
   seed, of a short line in `page.language` in her way of speaking (from `presenter_character`),
   into the presenter's drafts:

   ```sh
   hear_voice.py <voice file> take <presenter folder>/bozze/voce "<the line>" 42
   ```

   It prints the take's path. Play it (`afplay <take>` on macOS, otherwise give the owner the path)
   and ask whether to keep her voice.
4. **Keep or change.** On a yes, declare the file in `[knowledge]` (`speech_voice = "<path>"`) and
   run `reelforge info --json`: the step is done. On a no, ask what to change (`voice_id`, model,
   settings), change only that in the file, say again that a take uses credits, and make another
   take. If the owner gives up for now, leave the file undeclared as a draft: the step stays
   missing, and next time the file is offered to start from.

**No key.** If the take stops because the key is missing (its line names the variable, for example
`ELEVENLABS_API_KEY is missing from the environment and from the .env files`), nothing was spent:
tell the owner the variable's name and that it goes in the environment or in the project's
`.env.local`, leave the file undeclared as a draft (as above), and skip the step: the rest of the
presenter goes on to section 8, which names the voice as the step for next time. Never read, print
or pass the key yourself.

## 8. Finish

When the status is `complete`, or the owner stops, run `reelforge info --json` and show that the
Brand pack loads with the presenter (`brand.presenter` true), then the status lines: what is done
and which step comes next time.

**Another outfit later**: write its prompt in `presenter_prompts` under its name, then draw,
approve and cut it as in *Drawing a sheet* (row "another outfit"): the base sheet as reference
keeps her the same.
