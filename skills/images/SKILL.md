---
name: images
description: Generate the images of a reelforge page with the project's Image Provider (Codex and the user's ChatGPT subscription by default, agy and the user's Google AI subscription, or an OpenAI-compatible image server) - the illustrations of an explainer's slides, the meme of a cover, or a presenter sheet (an outfit, expressions) - drawn as reusable assets, approved by the user one by one and kept in the project's image library. Use when an explainer asks for an illustration, when a meme was chosen (after find-meme), or when a new outfit or expression sheet of the presenter is needed.
argument-hint: "<post id> | meme <post id> | outfit <name> | expressions <outfit> <1-4>"
---

# Images

Request: `$ARGUMENTS`. Run every command from the project root.

## 0. The project

Run `reelforge info --json`. If it fails (no `reelforge.toml`, a broken brand pack), stop and
show its one line: nothing here works without the configuration. From the JSON:

- `root`, `states` (the post is in the folder of its state, `<state path>/<post id>/`);
- `page.language`: the language of every word that ends up on an image (titles, captions, meme
  lettering). Prompts to the Image Provider are in English. Talk to the user in the user's
  language;
- `providers.images`: the Image Provider that draws, `codex` (Codex logged in with the user's
  ChatGPT account, no paid API), `agy` (the Antigravity CLI logged in with the user's Google AI
  subscription, no paid API) or `openai-compatible` (a server with the OpenAI images API, its
  settings in `provider_settings.images`, or in `provider_settings["images.openai-compatible"]`
  when it is declared but not the default). The `reelforge` commands below use it on their own;
  never call a provider directly. `image_providers` lists every declared one, in order of
  preference: when the user asks for another of them (its quota is used up, its style fits
  better), add `--provider=<name>` to `reelforge image` or `reelforge illustration` for that run.
  If the provider stops (not logged in, quota used up), show its line and ask before switching:
  never switch on your own;
- `brand.presenter` and `brand.file`: with a presenter, read its `[presenter]` table in
  `brand.file` (`folder`, relative to `root`; `base_outfit`; `poses`; `expressions`);
- `knowledge`, the project files this skill reads, each only if `exists` is true:

| Key | What it gives | Without it |
| --- | --- | --- |
| `image_library` | the folder of the approved reusable images, with an index | images go only into the post; say which key to declare |
| `meme_library` | the folder of the approved memes and scenes with the presenter | memes go into `image_library` |
| `images` | the project's own rules for images (where they may appear, its examples, how it saves them) | the generic method below |
| `presenter_character` | who the presenter is: look and character | her sheet and poses only |
| `presenter_guide` | her outfits, poses and expressions: how each looks and when to use it | the pose and expression names of `[presenter]` |
| `presenter_prompts` | the prompt of each outfit sheet and of the expression sheets | presenter sheets stop: ask the user for the prompt |

The project's `images` file wins over this skill where they differ: it may forbid images in
some post types, name a reference meme for the lettering, or say how approved images are saved.

**Where images go.** Every image is born as a draft, printed by the command that draws it: in
`<drafts>/<kind>/`, where `<drafts>` is `bozze/` in the presenter folder (or in the brand folder,
`folders.brand`, without a presenter) and the kind is `fogli/` (sheets), `meme/` or
`illustrazioni/`. It goes into a post, the poses or a library **only after the user's yes**.
Every image spends: the ChatGPT subscription quota with Codex, the Google AI subscription quota
with agy, the server's credits or time with `openai-compatible`. One image at a time, at most three in parallel, never big batches. An image
takes about a minute.

**An image is an asset, not a post.** Draw the concept, so it serves the posts to come too: the
words, the figures and the reference to the post are the card's job (`title`, `caption`). A meme
is generated without lettering, the scene alone. Approved reusable images live in the libraries,
never among the renders (`folders.renders`).

Hard rules for every image: no real people or recognizable characters, no lettering, figures,
logos, brand marks or a real company's product; flat 2D style, never photorealistic (a realistic
generated image would need an AI label). Public symbols (a flag, a map) are fine.

## Illustrations of an explainer

1. **The library first.** For every slide of the post's `copy.json` that has `image`, or that
   the user wants illustrated, look in the index of `image_library` for an image that already
   holds the title. If there is one, show it to the user (SendUserFile, or its path) and, on a
   yes, go to step 5.
2. **The subject.** Otherwise write the subject in English, one or two sentences: the general
   concept behind the title, with objects and symbols (a pair of scissors cutting a map into
   pieces for "a fragmented market", not for the bill of that day), and a tone (ironic,
   optimistic). The style, the white background, the bans and the request for a generic asset
   are added by the command: the subject never has people, lettering, figures, dates, logos or a
   company's products.
3. **Generate.** With a presenter: `reelforge illustration <name> "<subject>"` (the style comes
   from her base sheet). Without a presenter the command stops: write a prompt file in the
   session's scratch folder with the style of the `images` file, or this one - "Modern flat 2D
   illustration, bold clean black outlines, simple cel shading with at most one shadow tone,
   crisp vector look. Draw no people at all. No text, no letters, no numbers, no logos, no brand
   marks. Square image, one centered illustration with generous empty margin, on a plain pure
   white background. It is a reusable stock asset: draw the general idea, with no detail tied
   to one specific date, event or post. SUBJECT: <subject>" - and run
   `reelforge image illustrations <name> <prompt.txt>`. `<name>` is short, lowercase with dashes,
   and names the concept, not the post (`scissors-map`, not `eu-bill-2`). Several illustrations
   run in parallel, one command each.
4. **Look and judge.** Look at every PNG: no people, lettering or brands, flat line with black
   outlines, a subject understood at a glance. If it fails, regenerate with a corrected subject.
   Then decide whether it is **a general asset**: it reads without the post's title, has no
   detail tied to a date, an event or a figure, and you could name at least one other post it
   would fit. Send it to the user (SendUserFile) with the verdict in one line ("reusable: also
   for runway and burn rate" or "only for this post: the broken flag points at that bill") and
   wait for the yes, image by image.
5. **Into the post and the library.** Copy every approved image next to `copy.json` as
   `<name>.png`, and in the slide write `"image": "<name>.png"` (in place of `text`, `items` or
   `value`) and, if needed, a `"caption"` of at most 12 words in `page.language`. If it is
   reusable and `image_library` is declared, copy it there too and add a row to its index
   (the Markdown file in the folder; create `index.md` with a "Image library" title if there is
   none), in the page language, with the columns already there or `| Image | What it shows |
   Concepts it holds | Posts that use it |`; if it came from the library, add the post to its
   row. Save as the `images` file says (for example a commit in the content repository). Then
   `reelforge check <post id>` and `reelforge render <post id>`.

## A meme on the cover

The format, the lettering and the blank template are chosen by the user among the proposals of
the `find-meme` skill. The cover takes the meme only if the post's model takes an image block
(`image`) as its first slide (the engine's explainer model does): `reelforge check` says so.

1. **Two references only.** The blank template (in `<drafts>/references/`, where `find-meme`
   put it) and, with a presenter, **one** PNG of her in the post's outfit (`outfit` of
   `copy.json`, else `base_outfit`), the pose or expression closest to the reaction:
   `<presenter folder>/<outfit>/<pose>.png`. The sheet with all the poses stays out: the Image
   Provider would copy them all.
2. **The prompt**, in English, in a file in the session's scratch folder. With a presenter:
   "Redraw this meme with this character in place of <the protagonist>, in her drawing style,
   same composition, poses and expressions". Without: "Redraw this meme as a flat 2D
   illustration, with simple, original, anonymous drawn characters in place of the people, same
   composition, poses and expressions". Then the reaction of each panel (astonished in the last
   one, not thoughtful, if the original is astonished), blank boards and signs, no lettering.
   `reelforge image memes <name> <prompt.txt> <template> [<pose.png>]`, with
   `<name>` = `meme-<origin>-<outfit>` (`meme-<origin>` without a presenter), where the origin is
   the name the meme is known by (`meme-gru-plan-formal`, `meme-drake-base`): found at a glance.
   One image, the whole scene: never a collage of cut-out poses.
3. **Look.** The presenter's style (or the page's flat style), the composition and the reaction
   of the original, no lettering, no real faces. If it fails, regenerate with a corrected
   prompt. Send it to the user (SendUserFile) and wait for the yes.
4. **The lettering**, the one chosen with `find-meme`, on the approved image, where the original
   has its text (the boards, the signs, the captions): large, bold, legible on a phone without
   zoom (the display font of the brand pack fits; the `images` file may name a finished meme to
   match). Save it next to `copy.json` as `meme.png` and get it approved with the lettering. The
   version without lettering goes into `meme_library` (or `image_library`), with a row in its
   index.
5. **Into the post.** The first item of `slides`:
   `{"kind": "image", "image": "meme.png", "title": "<title>", "image_has_presenter": true}`
   (`image_has_presenter` only if she is in it; the title at most 5 words and 20 characters, in
   `page.language`), then `reelforge check <post id>` and `reelforge render <post id>`.

## A presenter sheet

Only with a presenter (`brand.presenter` true); without one, say the brand pack has none
(`[presenter]` in `brand.toml`) and stop.

1. **The prompt.** The outfit's prompt in `presenter_prompts` (for the expressions, its section
   on the expression sheets, with the line of the outfit), in a file in the session's scratch
   folder. Without the file, ask the user for the prompt: look, clothes, the poses in the order
   of `[presenter].poses`, three per row on a white background.
2. **Generate.** `reelforge image sheets <outfit> <prompt.txt>
   <presenter folder>/<base_outfit>/foglio.webp`: the base sheet keeps the presenter the same.
3. **Cut and show.** After the user's yes to the sheet: `reelforge outfit <sheet> <outfit>`
   (the six poses, in the order of `[presenter].poses`) or `reelforge expressions <sheet>
   <outfit> <1-4>` (the expression sheet with that number in `[presenter].expressions`), with
   `<drafts>/fogli/<outfit>.png` as the sheet. Look at the poses on the darkest and the most
   saturated background of the page before using them: eyes and soles stay white, no white
   between hair and legs, the marks all in place. A logo hinted on the shoes is fine. Then
   update `presenter_guide` if the project keeps one (the outfit is done).
