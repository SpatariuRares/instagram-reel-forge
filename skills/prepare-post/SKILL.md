---
name: prepare-post
description: Prepare one reelforge post (reel, carousel, single image, explainer) from facts to an approved render: research, texts, critiques, design, images, render, owner approval with `reelforge approve`. Use for a new post, a redo, or one piece (reel, carousel, image, caption); starts from a Post brief when one exists.
argument-hint: "<post id> [post type] [reel|carousel|image|caption]"
---

# Prepare a post

Post: `$0`. Post type: `$1` (for a new post). A last argument `reel`, `carousel`, `image` or
`caption` redoes only that piece (section 9). Talk to the user in their language; write every text
of the post in the page's content language.

## 0. The project

Run `reelforge info --json`. If it fails, show its line and stop (a missing configuration is the
`init` skill's job). It gives the folders, `states`, `page` (`language`, `formats`, `preset`),
`post_types`, `brand.presenter`, `reader_test` and `knowledge`; `reelforge --help` lists the
commands. `page.preset` is already merged with the brand pack: never merge or guess it.

Read the knowledge files that exist and say in one line which are missing. `prepare_post` holds
the project's rules for this flow and **wins over this skill and over any creative idea**; read
what it names first. `copy_rules`, `voice`, `presenter_character`, `lessons`, `hook_examples`,
`swipe` and `niche` shape the texts; `image_library`, `meme_library` and `direction_decisions`
serve the images and the review.

The post is `<id>/` in one of the `states.<state>.path` folders, rewritten where it is; otherwise
it is a new draft of type `$1` (or the only `post_types` key; ask when there are several). A test
post lives in `folders.examples` and every command takes `--example`. Work files go in
`<renders>/<id>/`: `plan.md` (design), `critique/` (`copy.md`, `substance.md`, `critique.md`),
`direction/direction.md`. Blank meme templates go in `<drafts>/references/` (`bozze/` in the
presenter folder, or `folders.brand` without a presenter).

## The brief

A post planned in a batch has `<renders>/<id>/brief.md` (`to-briefs`). Without one, skip this
section. With one, run the frontier on its folder:

```sh
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/../to-briefs/scripts/frontier.py <renders or examples folder> --json
```

A problem naming this brief, or state `blocked`: show it (naming the briefs in `waiting_on`) and
stop before any work. `ready`: set it in progress and go on; `in-progress` or `done`: go on.

```sh
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/../to-briefs/scripts/brief_status.py <path of the brief> in-progress
```

The brief holds decisions already made with the owner (type, formats, angle, hook, facts, model,
acceptance criteria): do not ask them again or invent others. Its `formats` replace `page.formats`
in this flow (render each with `reelforge render <id> <piece>` when they are fewer). If `$1` names
another type, ask which wins. `prepare_post` rules still win over the brief. Tell the owner every
departure from the brief when it happens and append it, dated and with the reason, to the brief's
`## Log`; never rewrite its decisions.

## The critiques of the page type

`page.preset.critiques` lists the critiques of this page; a critique not listed is not run (say
once which ones the page type skips). An unknown name in the list is a skill of that name: run it
with the text critiques and show its verdict at the approval.

A new post goes through the listed critiques before approval. After a change, redo what the
change affects and say so to the owner: a text change re-runs the text critiques that apply and
`reelforge check`; an image or block change re-renders and re-checks the result. A bare render
followed by "shall I approve it?" skips that.

When a project tool launches this skill with its own instructions, its stops replace the waits for
the user below.

## 1. Length

If `page.formats` includes `reel` and the model uses `reel_seconds` (not a news recap, which lasts
as long as its news), ask the user the maximum length of the reel and wait.

If the post makes no reel (`page.formats`, or the `formats` of its `copy.json`, omits `reel`),
skip the question: a post without a reel has no `reel_seconds`, and `reelforge check` neither
requires nor checks it.

## 2. Facts and texts

With a reader test (`reader_test` not null and the post makes a carousel), follow
[reader-test.md](reader-test.md) instead, then continue at step 3.

Write `facts.json` (with `reelforge facts <type> <id>` plus web research; every fact has its
source URL) and `copy.json`, with the length from step 1, the brief's decisions and what the user
asked to change. `agents/post-writer.md` describes how; you may do it yourself or launch the
`post-writer` agent, which is useful when the research is long and a fresh context helps. Either
way, read the resulting `copy.json` yourself.

The plugin's PostToolUse hook runs `reelforge check` after every edit of `copy.json` or
`facts.json` and reports the rules it breaks: fix them.

## 3. The critiques of the texts

Run, without waiting to be asked, the text critiques the list names:

- `copywriter`: hook score, failed tests, copy rules of the page type, rewrites. Apply the rewrite
  it picks or a better one; if it is still not satisfied after a rewrite, show the user the
  alternatives and let them choose.
- `substance`: whether the text is true, precise, logical and useful. Apply its corrections; if it
  says to rethink the post, show the angle it proposes and let the user choose.
- `find-meme`: when the cover can carry a meme (the model's first slide is an image block) and has
  no approved one. Its proposals go into the design; re-run it if the hook changes.

## 4. The design

Design first, generate after: the user approves the design before any image or voice is
generated. Write `<renders>/<id>/plan.md` for the formats: scenes and timing for a reel, slides
for a carousel, one frame for an image, with the blocks, their content and the assets they need.
A meme goes on the cover, full width; with `find-meme`, show its proposals with their templates
(or the brand pack's cover art) for the user to choose.

With a presenter in a reel, she lives inside the animation: each scene says where she stands in
the reel's world at the scale of the objects and what she does (walks, points, holds what
appears), never a still figure in a corner changing pose. List the poses she needs to move.

When the list names `director`, run `director plan <id>` and put its proposals next to the scenes
they touch. Show the design and **wait for the yes**.

## 5. Images and voice

After the yes, ask the `images` skill for each image the design needs and have each approved
before it enters the post; reuse `image_library` and `meme_library` when one fits.

For a reel with a spoken voice (the project's rules or the user's request), run the `voice` skill
on the final texts, one script block per reel scene. With `voice.wav` and `timings.json` in the
post's `voices/`, `fill` and `render` align each voiced scene to its block and put the music under
the voice.

## 6. Blocks and render

A post is composed from blocks (engine and brand pack, a folder each with `__init__.py` and its
templates in `hyperframes/`) picked by the model. A new block goes in the brand pack, uses its
tokens, never copied values, and needs approval. An engine block is never changed from a project:
report the problem. `reelforge sync` previews the models under `<renders>/preview/`. When a command
stops on a breaking change, it names the file. The fixes: a block with sounds needs
`hyperframes/reel.json` (`{"sounds": {"<id>": {"track": <n>}}}`); a model drops `music_track=` and
`cut_track=` (with `music_after_cuts=True` if the music sat above the cuts); a brand pack block's
templates move next to it:

```sh
mkdir hyperframes && find . -maxdepth 1 \( -name 'carousel.*' -o -name 'reel.*' -o -name 'image.*' \) \
  -exec git mv {} hyperframes/ \;
```

`reelforge render <id>` prepares, checks and renders the formats in `page.formats` into
`<renders>/<id>/`: `reel.mp4`, `post-N.jpg` (`post-N.mp4` for an animated slide), `image.jpg`, and
always `caption.txt` and `handoff.json`. If it stops on a rule, fix `copy.json`; if the reel is
slow, the cause is almost always a block. HyperFrames runs at the version the project's
`package.json` pins, never the latest.

## 7. The review

Look at the rendered media yourself first: readable text, nothing cut, brand colours. For a reel,
run the listed reel critiques together: `reel-critic` (naming the page's main metric) and
`director reel <id>`. If the critic says to redo, fix the text or the model and render again.

Then show the files, the caption, the verdicts and the director's proposals (with a brief, each
acceptance criterion with its verdict) and **wait for the approval**. Apply director proposals on a
model only after the user's yes, and record each answer and why in `direction_decisions`. A new
trait of the presenter goes into `presenter_character` only after the yes; note details an
approved post used there.

## 8. Approval: where the flow stops

After the user's explicit yes, run `reelforge approve <id>`: it moves the post to the approved and
commits and pushes when the content folder is its own git repo. If it prints `not committed: …`,
commit the move as the project does or tell the owner; on a post already approved, commit only its
changed files. Show any line where approve stops. With a brief not yet `done`, set it to `done`
with the status script.

The flow ends at the approved post. Dates, queue and publishing belong to the project: say the
next step `prepare_post` names, if any, and stop. Never publish or upload anything.

## 9. One piece only

"Only the reel / carousel / image / caption" redoes that piece and nothing else:

- No new research; change only the fields that piece reads. If the request touches shared fields
  (a hook used by carousel and image), propose redoing the affected pieces.
- Design only if the shape changes; the caption has none.
- Only the listed critiques of that piece: `copywriter` on changed fields (`substance` if a claim
  changes); `reel-critic` and `director` only for the reel.
- Render only the piece: `reelforge render <id> reel|carousel|image|caption`, even if absent from
  `page.formats`. It refreshes `handoff.json` and leaves the other pieces untouched.
- With a brief, skip the frontier and the status; its decisions still hold and departures are
  logged as above.
- At the approval, show the redone piece and what changed; then step 8.
