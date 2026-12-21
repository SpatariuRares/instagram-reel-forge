---
name: images
description: Generate reelforge page images with the project's Image Provider (codex, agy or openai-compatible) - explainer slide illustrations, a cover meme, presenter outfit or expression sheets - as reusable assets the user approves one by one into the image library. Use when an explainer needs an illustration, after find-meme, or for a new presenter sheet.
argument-hint: "<post id> | meme <post id> | outfit <name> | expressions <outfit> <1-4>"
---

# Images

Request: `$ARGUMENTS`. Run every command from the project root.

## The environment

`reelforge info --json` gives everything (if it fails, show its one line and stop): `root`,
`states`, `page.language` (the language of any words on an image; prompts are in English),
`providers.images` and `image_providers` (declared providers in preference order, settings in
`provider_settings`), `brand.presenter` / `brand.file` (its `[presenter]` table: `folder`,
`base_outfit`, `poses`, `expressions`), and `knowledge` (use a file only if `exists`):

- `image_library`: approved reusable images with an index; `meme_library`: memes and presenter
  scenes (defaults to `image_library`). Without them, images go only into the post; say which key
  to declare.
- `images`: the project's own image rules. They win over this skill.
- `presenter_character`, `presenter_guide`, `presenter_prompts`: who she is, when to use each
  outfit/pose/expression, and the sheet prompts. Without `presenter_prompts`, ask for the prompt.

Commands that draw: `reelforge illustration <name> "<subject>"` (presenter style from her base
sheet; stops without a presenter), `reelforge image illustrations|memes|sheets <name> <prompt.txt>
[references…]`, and the cutters `reelforge outfit`, `reelforge expressions`. They call the
provider themselves; never call a provider directly. Each prints the draft it wrote under
`<drafts>/<kind>/` (`bozze/` of the presenter folder, or of `folders.brand` without one). Add
`--provider=<name>` only when the user picks another declared provider. If a provider stops (not
logged in, quota used up), show its line and ask before switching: never switch on your own, and
never use a provider the project did not declare.

## Rules that cost or harm if broken

- Every image spends subscription quota or server credits, about a minute each. Keep parallel
  runs small (at most three), never big batches.
- A draft enters a post, the poses or a library **only after the user's yes**, image by image
  (show it with SendUserFile or its path).
- An image is an asset, not a post: draw the general concept so later posts can reuse it; titles,
  figures and the post's specifics belong to the card (`title`, `caption`). Reusable images live
  in the libraries, never in `folders.renders`. Name files by concept (`scissors-map`, not
  `eu-bill-2`).
- No real people or recognizable characters, no lettering, figures, logos, brand marks or real
  products; flat 2D, never photorealistic (that would need an AI label). Public symbols are fine.

## Illustrations of an explainer

Check the `image_library` index first for an image that already holds the slide's idea. Otherwise
write a one-or-two-sentence English subject (objects, symbols, tone; never people, text, dates,
logos). Without a presenter, write a prompt file with the `images` style, or this one: "Modern flat
2D illustration, bold clean black outlines, simple cel shading with at most one shadow tone, crisp
vector look. Draw no people at all. No text, no letters, no numbers, no logos, no brand marks.
Square image, one centered illustration with generous empty margin, on a plain pure white
background. It is a reusable stock asset: draw the general idea, with no detail tied to one
specific date, event or post. SUBJECT: <subject>".

Look at each PNG before showing it, and tell the user in one line whether it is reusable and for
what. On approval, copy it next to `copy.json` as `<name>.png`, set the slide's `"image"` (in place
of `text`, `items` or `value`) and optionally a `"caption"` of at most 12 words in `page.language`.
If reusable and `image_library` is declared, copy it there and add or update its index row (create
`index.md` with columns `| Image | What it shows | Concepts it holds | Posts that use it |` if none).
Then `reelforge check <post id>` and `reelforge render <post id>`.

## A meme on the cover

The format, lettering and blank template come from `find-meme`. The cover takes a meme only if the
model's first slide accepts an `image` block (`reelforge check` says so).

- Attach two references only: the blank template (`<drafts>/references/`) and, with a presenter,
  **one** pose PNG in the post's outfit closest to the reaction. Never the full pose sheet: the
  provider copies every pose.
- Prompt: "Redraw this meme with this character in place of <the protagonist>, in her drawing
  style, same composition, poses and expressions" (without a presenter: "…as a flat 2D
  illustration, with simple, original, anonymous drawn characters in place of the people…"), plus
  each panel's reaction, blank boards and signs, no lettering. One whole scene, never a collage.
  `reelforge image memes meme-<origin>[-<outfit>] <prompt.txt> <template> [<pose.png>]`.
- After approval add the chosen lettering where the original has text, large and bold enough to
  read on a phone (the brand's display font), save as `meme.png` next to `copy.json` and get it
  approved again. The unlettered version goes to `meme_library` with an index row.
- First slide: `{"kind": "image", "image": "meme.png", "title": "<title>", "image_has_presenter":
  true}` (the flag only if she is in it; title at most 5 words / 20 characters), then check and
  render.

## A presenter sheet

Only with `brand.presenter` true; otherwise say the brand pack has no `[presenter]` and stop. The
first base sheet and talking sheets are the `init-presenter` skill's job.

Put the outfit's (or expression sheet's) prompt from `presenter_prompts` in a scratch file and run
`reelforge image sheets <outfit> <prompt.txt> <presenter folder>/<base_outfit>/foglio.webp`: the
base sheet keeps her consistent. After the user's yes, cut with `reelforge outfit <sheet> <outfit>`
or `reelforge expressions <sheet> <outfit> <1-4>`. Check the poses on the page's darkest and most
saturated backgrounds (eyes and soles stay white, no white between hair and legs, marks in place),
then update `presenter_guide` if the project keeps one.
