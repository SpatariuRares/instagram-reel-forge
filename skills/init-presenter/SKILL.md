---
name: init-presenter
description: Set up the presenter of a reelforge page step by step and resume where it stopped - who she is and her look (`presenter_character`), the base outfit prompt (`presenter_prompts`) and the `[presenter]` table of `brand.toml`, the base outfit sheet drawn with the `images` skill and cut into one PNG per pose, then her expressions, her guide, her talking poses with mouths and eyelids, and her voice. A status script says which steps are done, missing or broken. Use when a page has no presenter yet (the `to do:` line of `init`), when the owner wants to continue a half-made presenter, add an outfit, or asks where the presenter stands.
argument-hint: "[status]"
---

# Init presenter

Request: `$ARGUMENTS`. With `status` (or a question such as "where is the presenter?"), only run
the status script (section 1), show its lines and stop. Run every command from the project root.

This skill drives the tools that already make each piece (`images`, `reelforge outfit`, and the
others named in each step); it never redraws or cuts an image another way. Talk to the owner in
their language, **one question at a time**, waiting for each answer. Write the knowledge files in
the language the project already uses for them (the language of its other knowledge files, else
`page.language`); prompts to the Image Provider are in English.

Every image generation spends: before each one, say that it uses Image Provider credits (the
ChatGPT subscription quota with `codex`, the server's credits or time with `openai-compatible`)
and wait for the owner's yes. At most three images in parallel, as the `images` skill says.

Never overwrite an approved sheet, a cut pose or an existing knowledge file: a step already done is
skipped unless the owner asks to redo it, and then only what they name is redone.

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
| `talking` | `[presenter.talking]` names talking poses, each with a fit file holding its mouths and eyelids |
| `voice` | `speech_voice` is declared, exists and has the section of `providers.speech`, without the template's placeholders |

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
it again before going on. Knowledge files go in the folder of the other knowledge files (else
`<brand>/knowledge/`), each declared with its path relative to `root`.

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

1. **Draw.** Say that drawing the sheet uses Image Provider credits, and on a yes follow the
   `images` skill for `outfit <base outfit>`: it reads the prompt you just wrote in
   `presenter_prompts`. The first sheet of the presenter has no earlier sheet to keep her the
   same, so it is drawn from the prompt alone.
2. **Approve.** Show the owner the sheet (its path in `<presenter folder>/bozze/fogli/`). If they
   do not like it, ask what to change, correct the prompt in `presenter_prompts` (say what
   changed), say again that a redraw uses credits, and draw again. Nothing is cut before a yes.
3. **Cut.** On the yes, `reelforge outfit <sheet> <base outfit>` cuts one PNG per pose into
   `<presenter folder>/<base outfit>/` and keeps the sheet there as `foglio.*`. If it stops because
   the extra `outfit` is missing, give the install line,
   `uv tool install --force "instagram-reel-forge[outfit] @ git+https://github.com/SpatariuRares/instagram-reel-forge@<plugin version>"`,
   and resume here once installed. Show the poses as the `images` skill says.

An approved sheet already in the outfit folder (the status says `the sheet foglio.* is there`) is
cut, never drawn again.

## 5. Steps `expressions` and `guide`

Not written yet: say the step is next and what it needs (the reason of the status), and stop.

## 6. Step `talking`

Not written yet: say the step is next and what it needs (the reason of the status), and stop.

## 7. Step `voice`

Not written yet: say the step is next and what it needs (the reason of the status), and stop.

## 8. Finish

When the status is `complete`, or the owner stops, run `reelforge info --json` and show that the
Brand pack loads with the presenter (`brand.presenter` true), then the status lines: what is done
and which step comes next time.

**Another outfit later**: write its prompt in `presenter_prompts` under its name, then draw,
approve and cut it as in section 4 with its name; the base sheet keeps her the same.
