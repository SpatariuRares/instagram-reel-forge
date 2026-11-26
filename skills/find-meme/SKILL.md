---
name: find-meme
description: Recommend the meme for the cover of a reelforge post, above all an explainer - three known formats in which the post's tension becomes the joke, with the page's presenter (if it has one) in place of the protagonist, the lettering and the blank template to redraw. Runs on its own in the post flow, next to the critiques of the texts, when the page type's critiques list it; use it also when someone asks for a meme for a post.
argument-hint: "<post id>"
context: fork
---

# Find a meme

Post: `$ARGUMENTS`. Run every command from the project root.

A meme is the post's **hook**: it sits on the cover, full width (the image block, `immagine`, as
the first slide), and makes whoever scrolls the feed laugh at first sight, on a phone. The
protagonist is the page's presenter, if it has one: the meme's scene redrawn in her style and
outfit, with our lettering. The job is to find the format in which the post's **tension** (what
one expects against what happens) becomes the joke. A meme stuck onto a post is worth less than
the post type's usual cover.

## 0. The project

Run `reelforge info --json`. If it fails, stop and show its one line. From the JSON:

- `page.preset.critiques`: the critiques of the page type. In the post flow this skill runs only
  when `page.preset.critiques` lists `find-meme`; when it does not, say that the page type takes
  no meme cover and stop. Asked directly for a meme on such a page, do the steps and mark the
  proposals as ideas;
- `states`: the post is in `<state path>/<post id>/`;
- `page.language`: the language of the lettering and the title;
- `brand.presenter` and `brand.file`: with a presenter, its `[presenter]` table (`folder`
  relative to `root`, `base_outfit`, `poses`, `expressions`);
- `knowledge`, each file only if `exists` is true: `voice` (the tone), `niche` (who the page
  talks to: the audience whose memes count), `lessons`, `images` (the project's rules for
  images and covers), `presenter_character` (who she is), `presenter_guide` (how her poses and
  expressions look), `meme_library` (or, without it, `image_library`: the memes already made and
  where they went out), `calendar` (the order of the posts). A missing one is a calibration
  skipped, not a stop: say which.

Only a post whose model takes an image block as its first slide gets a meme cover (the engine's
explainer model does; `reelforge check` stops on a model that does not). For any other post say
so and, if the user still wants ideas, do the steps marking the proposals as ideas. The `images`
file may say more (which post types never get a meme).

## Steps

1. **Read.** The post: `copy.json` (`hook`, `caption`, `slides`, `outfit`) and `facts.json`; the
   knowledge files above; the neighbouring posts with their covers (the three before and after in
   `calendar`, or, without it, the most recent ones in the approved and published states). Done
   when you can say the post's tension in one sentence.
2. **Search the formats.** At least six candidates among the formats the audience of `niche`
   recognizes today, in the page's language and culture (with WebSearch, if you are not sure a
   format is still alive), then keep the best three. Each passes every test:
   - **the joke is the post**: every panel is a piece of the post (the promise, the reality, the
     reaction), the joke reads without the rest and makes one want to swipe;
   - **one protagonist**: the presenter takes the protagonist's place (without a presenter, an
     anonymous drawn figure); the other roles become objects, signs or lettering. Keep the
     composition, not who was there: no faces of real people or recognizable characters;
   - **the true reaction**: the original's expression (astonished, panicking, smug), one the
     presenter has among her poses and expressions or that can be described to Codex;
   - **short lettering**: at most 5 words per panel, in `page.language`, legible on a phone
     without zoom; true according to the research, every figure from a fact in `facts.json`;
   - **the page's tone** (`voice`): it teases the situation or the stereotype, never a company
     or a person; on a delicate topic the cover stays without a meme;
   - **variety**: a format different from the memes of the neighbouring posts; one from the
     library is fine if the joke holds, saying where it already went out;
   - **the title**: the block puts above the image a `title` of at most 5 words and 20
     characters.
3. **The blank template.** For each of the three find the template without lettering (imgflip or
   similar) and download it into the drafts' references folder: `<drafts>/references/`, where
   `<drafts>` is `bozze/` in the presenter folder (in `folders.brand` without a presenter).
   `ffmpeg -loglevel error -y -i <url> <drafts>/references/<format>.png` (it converts any image
   format to PNG). Look at every file: it is that format, without lettering. A format without a
   blank template leaves its place to the next candidate. Done when you have three files.
4. **Return the proposals**, the best first, each with: the format, the template file and its
   link, the joke in one line, panel by panel what the presenter does and the lettering, the
   `title`, why it stops the thumb and what might not be understood. If none reaches the bar, say
   so: the cover stays the usual one. The user chooses in the post's flow; the chosen meme is
   generated by the `images` skill, "A meme on the cover".
