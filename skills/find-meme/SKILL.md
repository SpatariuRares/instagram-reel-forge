---
name: find-meme
description: Recommend a meme for a reelforge post's cover, above all an explainer - three known formats where the post's tension becomes the joke, the presenter as protagonist, lettering and blank template. Runs in the post flow when the page type's critiques list it, or when asked for a meme for a post.
argument-hint: "<post id>"
context: fork
---

# Find a meme

Post: `$ARGUMENTS`. Run every command from the project root.

A meme is the post's **hook**: full width on the cover (an image block, `image`, as first slide),
making a phone scroller laugh at first sight. The job is to find the format where the post's
**tension** (what one expects against what happens) becomes the joke. A meme stuck onto a post is
worth less than the usual cover.

## The project

Run `reelforge info --json`; if it fails, show its one line and stop. In the post flow this skill
runs only when `page.preset.critiques` lists `find-meme`; otherwise say the page type takes no
meme cover and stop. Asked directly on such a page, or for a post whose model has no image block
first (`reelforge check` stops on those), mark the proposals as ideas.

Read the post in `<state path>/<post id>/` (`copy.json`, `facts.json`), its neighbours and their
covers (three before and after in `calendar`, else the latest approved and published). Use
`page.language` for lettering and title, and `brand.presenter` with the `[presenter]` table of
`brand.file` (`folder`, `base_outfit`, `poses`, `expressions`). Knowledge files, when they exist
(a missing one is a skipped calibration, say which): `voice`, `niche` (whose memes count),
`lessons`, `images` (rules for images and covers, e.g. post types that never get a meme),
`presenter_character`, `presenter_guide`, `meme_library` (else `image_library`: memes already made
and where they went out), `calendar`.

## What a good proposal passes

Consider several formats the `niche` audience recognises today, in the page's language and
culture (search the web if unsure a format is still alive), and keep the best three that pass:

- **The joke is the post**: every panel is a piece of it (promise, reality, reaction), the joke
  reads alone and makes one want to swipe.
- **One protagonist**: the presenter (else an anonymous drawn figure); other roles become objects,
  signs or lettering. Keep the composition, never real faces or recognisable characters.
- **The true reaction**: the original's expression, one the presenter has or that can be described
  to the image generator.
- **Short lettering**: at most 5 words per panel, readable on a phone, every figure from
  `facts.json`.
- **The page's tone**: teases the situation or stereotype, never a company or person; a delicate
  topic gets no meme.
- **Variety**: different from the neighbours' memes; a library meme is fine if the joke holds, saying
  where it already went out.
- **The title**: the block puts a `title` above the image, at most 5 words and 20 characters.

## The blank template

For each of the three, download the template without lettering (imgflip or similar) into
`<drafts>/references/`, where `<drafts>` is `bozze/` in the presenter folder (in `folders.brand`
without a presenter): `ffmpeg -loglevel error -y -i <url> <drafts>/references/<format>.png`. Look
at each file; a format without a clean blank template gives its place to the next candidate.

## The answer

Three proposals, best first, each with: format, template file and link, the joke in one line,
panel by panel what the presenter does and the lettering, the `title`, why it stops the thumb and
what might not be understood. If none reaches the bar, say so: the cover stays the usual one. The
user chooses in the post flow; the `images` skill draws the chosen meme ("A meme on the cover").
