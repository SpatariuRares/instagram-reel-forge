---
name: prepare-post
description: Prepare one post of a reelforge project (an Instagram page made with the instagram-reel-forge engine) from facts to an approved, rendered post — facts and web research, texts, the critiques of the texts, the scene-by-scene design, images, render, the critiques of the reel and the owner's approval with `reelforge approve`. Use when someone asks for a new post (including a reel, carousel, single image or explainer), or to redo a post or one of its pieces (reel, carousel, image or caption). A post planned in a batch starts from its Post brief (`to-briefs`): a blocked brief stops the flow, a ready one skips the choices it already holds. It stops at the approved post: dates, queue and publishing belong to the project.
argument-hint: "<post id> [post type] [reel|carousel|image|caption]"
---

# Prepare a post

Post: `$0`. Post type: `$1` (for a new post). A last argument `reel`, `carousel`, `image`
or `caption` redoes only that piece (section 9); without it, use the whole flow for `page.formats`.

This skill holds the method; the project holds its rules. Talk to the user in their language;
write every text of the post (copy, caption, hooks, slides) in the content language of the page.

## 0. The project

Run `reelforge info --json` from the project. If it fails (no `reelforge.toml`, a broken brand
pack), show its one line and stop; a missing configuration is the `init` skill's job. If
`reelforge` is not on PATH, say to install it at the plugin's version and stop. From the JSON keep
`root`, `folders` (`content`, `renders`, `examples`, `brand`), `states`, `page.language`,
`page.formats`, `page.preset`, `post_types`, `brand.presenter` and `knowledge`.

`page.preset` is the Page Type Preset, already merged with the brand pack's overrides: never merge
or guess it yourself. Its `critiques` decide which critiques this flow runs (next section), and its
`copy_rules` and `metric` are read by the critics themselves.

Read the knowledge files that exist, and say in one line which of these are declared but missing
(`exists: false`) or not declared, then go on with the generic method:

- `prepare_post`: the project's own rules for this flow (where the facts come from, the fields of
  its models, its sources, what follows the approval). **Its rules win over any creative idea and
  over the defaults of this skill**; where it names a file to read first, read it.
- `copy_rules`, `voice`, `presenter_character` (only with a presenter), `lessons`,
  `hook_examples`, `swipe`, `niche`: the `post-writer` agent and the critics read them; you need
  them to judge their answers.
- `image_library` (step 5) and `direction_decisions` (step 7).

The folders of a post's work, outside the content folder (for a test post, the same ones under
`<examples>/<id>/`):

- `<renders>/<id>/plan.md`: the design, scene by scene (step 4);
- `<renders>/<id>/critique/`: the verdicts of the critiques, `copy.md` (`copywriter`),
  `substance.md` (`substance`) and `critique.md` (`reel-critic`, with its frames);
- `<renders>/<id>/direction/direction.md`: the proposals of `director`;
- `<drafts>/references/`: the blank meme templates of `find-meme`, where `<drafts>` is `bozze/` in
  the presenter folder (in `folders.brand` without a presenter); the `images` skill reads them
  there.

The post: look for `<id>/` in the folder of each state (`states.<state>.path`). Found, it is
rewritten where it is. Not found, it is a new draft: its type is `$1`, or the only key of
`post_types`; with more than one and none given, ask which.

A test post (a case for a check, a model or a text to try) lives in `folders.examples`, never with
the real posts: every command then takes `--example`.

## The brief

A post planned in a batch (the `to-briefs` skill) has a **Post brief**: `<renders>/<id>/brief.md`
(`<examples>/<id>/brief.md` for a test post). Look for it. **Without one, skip this section**: the
flow below is unchanged and says nothing about briefs.

With one, run the frontier script of `to-briefs` on the folder that holds it, from the project
(`python3 …` works as well when `python3` is 3.11 or later):

```sh
uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/../to-briefs/scripts/frontier.py <renders or examples folder> --json
```

Find the post's id in `briefs`, then:

- **A problem names this brief** (in `problems`): show those lines and stop; the `to-briefs`
  skill fixes the brief.
- **`blocked`**: stop before any work, in one line naming the briefs in `waiting_on` (for example
  "rent-or-buy is blocked by winter-outfit: make it first"). Start nothing.
- **`ready`**: set it in progress, then go on:

  ```sh
  uv run --no-project --python '>=3.11' python ${CLAUDE_SKILL_DIR}/../to-briefs/scripts/brief_status.py <path of the brief> in-progress
  ```

- **`in-progress`** (a session resumed) or **`done`** (a redo of a post already approved): go on
  without changing the status.

The brief holds decisions already made with the owner. Take them as decided: **do not ask them
again and do not invent others**.

- **Type**: a new draft takes its type from the brief's `type`, not from `$1` or a question. If
  `$1` names another type, say so and ask which one wins.
- **Formats**: the brief's `formats` replace `page.formats` everywhere in this flow (the length
  question, the design, the render, the critiques of the reel). When they are fewer than
  `page.formats`, render each one with `reelforge render <id> <piece>` instead of the bare render.
- **Angle, hook, facts to use and model**: pass them to the `post-writer` (step 2) as decided. It
  writes the facts listed in the brief, with their sources, and uses the brief's hook and angle;
  it may still add the research the facts need.
- **Acceptance criteria**: each criterion names a critique; the critiques this flow already runs
  check them. At the approval (step 7) show each criterion with its verdict.

The project's `prepare_post` rules still **win over the brief**: when one contradicts it, follow
the rule.

**Every departure from the brief** (a project rule that wins, a critique that rejects its hook or
angle, a fact that turns out false, a format dropped, the owner changing their mind) is told to the
owner in one line when it happens, and appended to the brief's `## Log` with the date, what changed
and why, for example:

```markdown
- 2026-12-01: hook "Renting is not throwing money away" replaced by "Rent is the price of
  freedom": `copywriter` scored it 5, under 7.
```

Edit only the `## Log` and, with the script, the status; never rewrite the brief's decisions.

## The critiques of the page type

`page.preset.critiques` lists the critiques of this page, and the flow runs those and no other:
in the critiques of the texts (step 3), on the design (step 4), on the reel if rendered
(step 7) and in a one-piece redo (section 9). Skip critiques the list does not name and omit
their verdicts; say once, in one line, which critiques the page type skips. Each step below
says what to do when the list names a critique.

A name in the list that no step below describes (a critique the brand pack adds) is a skill of
that name: run it on the post with the critiques of the texts, and show its verdict at the
approval with the others.

## The whole flow, always

Design first, generate after. After the texts and before any image or render, the user approves
the **design** for the selected formats (step 4). The critique after the render is a check, not the way to
design. **Every new render redoes the whole flow**, also for an approved post and also when little
changed (a text, an image, a block): the listed critiques of the texts, the design (with
`director` when listed), images, render, the listed critiques of the reel if rendered, the user's
approval. Never a bare `reelforge render` followed by "shall I approve it?". The only exception
is the one-piece redo the user asks for (section 9).

When a project tool launches this skill on its own (a studio panel, a script) and gives you its
instructions, every wait for the user below becomes the kind of stop those instructions describe;
the rest of the flow stays.

## 1. Length

If `page.formats` includes `reel` and the model uses `reel_seconds` (such as the Engine explainer
or promo; not a news recap, whose reel lasts as long as its news), ask the user the maximum length of the reel (for example 30, 40 or 60 seconds) in one
direct question and wait. Pass that length to the post-writer.

If the post makes no reel (`page.formats`, or the `formats` of its `copy.json`, omits `reel`),
skip the question: a post without a reel has no `reel_seconds`, and `reelforge check` neither
requires nor checks it.

## 2. Facts and texts: the `post-writer` agent

**With a reader test** (`reader_test` of `reelforge info --json` is not null and the post makes a
carousel): read [reader-test.md](reader-test.md) and follow it in place of this step; it ends with
the owner's pick, then continue at step 3.

Launch the `post-writer` agent with the post id, its type (for a new post), the length
instructions from step 1 if applicable, and what the user asked to change. It writes `facts.json`
(the source of the type and the web research, every fact with its URL) and `copy.json`, and returns
them with the new facts and, if a hook does not convince it, an alternative. Read the `copy.json`
it returns yourself.

## 3. The critiques of the texts

Launch together, without waiting for the user to ask, every critique of the texts that
`page.preset.critiques` lists:

- the `copywriter` skill on the post, which also applies the copy rules of the page type. If it
  says to rewrite, apply the rewrite it picks (or a better one that passes its tests) and run it
  again. At most two rounds: if the hook stays under 7, show the user its alternatives and let
  them choose.
- the `substance` skill, which judges whether the text is true, precise, logical and useful.
  Apply its corrections; if it says to rethink the post, show the user the angle it proposes and
  let them choose.
- the `find-meme` skill, when the cover can carry a meme (the post's model takes an image block as
  its first slide) and has no approved one yet. Its three proposals go into the design, with
  their blank templates in `<drafts>/references/`. If the critiques change the hook, run it again
  on the new hook.

The critics write their verdicts in `<renders>/<id>/critique/` (`copy.md`, `substance.md`).

After every change to `copy.json` the plugin hook runs `reelforge check`: fix what it lists.

## 4. The design

Write the design in `<renders>/<id>/plan.md` for the formats in `page.formats`: scenes and their
timing for a reel, slides for a carousel, or one frame for an image. Specify the blocks, what
appears in them and the assets they need. A meme goes on the cover, full width. When `find-meme` ran,
the design also holds the choice of the cover: its three proposals with their empty templates
(send the images to the user), or the cover art of the brand pack.

For a reel with a presenter (`brand.presenter` true), **she is animated and inside the animation**:
in every scene the design says where she stands in the world of the reel, at the scale of the
objects, what she does (walks, points inside the image, holds what appears) and how the
style touches her; never standing still in a corner in front of the scene, changing pose. The
poses she needs to move (a two-frame walk, a gesture on the beat) are listed with the images.

When the preset lists `director`, run the `director` skill on the design (`director plan <id>`:
it reads that same `plan.md`) and put its proposals in `plan.md`, next to the scenes they touch.
Show the design in chat and **wait for the yes**.

## 5. Images and voice

After the yes, ask the `images` skill for every image the design needs (an illustration of a
slide, the chosen meme, the poses of the presenter) and have each approved before the render: an
image goes into the post only once approved. Reuse the approved images of `image_library` (and
the memes of `meme_library`) when one fits.

If `page.formats` includes `reel` and it has a spoken voice (the project's rules or the user asks
for one), run the `voice` skill on the final texts: script, synthesis, the user's ear. Its script
has one block per reel scene, in order, up to as many blocks as scenes. Unvoiced scenes keep the
length of their block, and the closing may have its block too. Once `voice.wav` and
`timings.json` (the voiceover) are in `voices/` of the post folder, `fill` and `render` align the
reel on them: each voiced scene lasts as long as its block, the voiceover becomes a track of the
reel and the music plays lower under it. They stop if only one of the two files is there, if one
of them cannot be read or if the script has more blocks than the reel scenes.

## 6. Blocks and render

A post is composed from blocks (a folder per block: its rules and measures in `__init__.py`, its
reel, carousel and optional image templates in `hyperframes/`, the folder of the Renderer), the
engine ones and those of the brand pack, picked by the post's model. If a block has no image
template, the Renderer uses its carousel template. A new block is a new folder in the brand
pack, to have approved: colours, fonts and shapes come from the tokens of the brand pack, never
copied values. Breaking changes, each stopping every command with one line naming the file: a
brand pack block with its templates still next to `__init__.py` (the move, from its folder,
whatever templates it has, is below); a block with sounds and no `hyperframes/reel.json` (write
the track of each: `{"sounds": {"<id>": {"track": <n>}}}`); a model passing `music_track=` or
`cut_track=` (drop them, and write `music_after_cuts=True` if the music was on a track above that
of the cuts).

```sh
mkdir hyperframes && find . -maxdepth 1 \( -name 'carousel.*' -o -name 'reel.*' -o -name 'image.*' \) \
  -exec git mv {} hyperframes/ \;
```

An engine block is not changed from a project: if the problem is there, report it.
`reelforge sync` prepares each model's preview in the configured formats under `<renders>/preview/`.

`reelforge render <id>` prepares, checks and renders only the formats in `page.formats`. In
`<renders>/<id>/`, look for `reel.mp4` for `reel`, `post-N.jpg` slides for `carousel` (`post-N.mp4` for an animated slide, a GIF or
MP4 image), and
`image.jpg` for `image`. It always writes `caption.txt` and `handoff.json`. The `image` render
composes the finished post from approved assets; the top-level `reelforge image` command
generates an asset with the Image Provider instead.

If render stops on a rule, fix `copy.json` as its list says. If it stops because the reel is slow
(still stretches, too long without a beat), the cause is almost always in a block. The command line of
HyperFrames is `npx --yes hyperframes@<version>`, with the version the scripts of the project's
`package.json` pin: the render uses that one, never the latest.

## 7. The review

Look at the rendered media yourself first: readable text, nothing cut, the colours of the brand.
If `page.formats` includes `reel`, launch together the reel critiques that `page.preset.critiques`
lists: `reel-critic` (verdict in `<renders>/<id>/critique/critique.md`, naming the page's main metric) and
`director reel <id>` (proposals in `<renders>/<id>/direction/direction.md`). If the critic says to
redo, fix (the text or the model, as it says) and render again until it passes.

Then show the user the files, the caption, the verdicts of the critiques that ran and the
proposals of the director, if it ran (with a brief, each acceptance criterion with its
verdict), and **wait for the approval**. The
director's proposals on a model are applied only after the user's yes; record the answer, yes or
no and why, in the `direction_decisions` file (the `director` reads it and never writes it), so
that it does not propose again what is decided. With a `presenter_character` file, a new trait of
hers is proposed to the user and written there only after the yes; when an approved post uses one
of her details, add it to what the file lists as already used.

## 8. Approval: where the flow stops

After the user's explicit yes, run `reelforge approve <id>`: it moves the post from the drafts to
the approved and, when the content folder is a git repo of its own, commits and pushes the move.
When it is not (a plain folder, or a folder inside the project's repo), approve only moves the post
and prints `not committed: …`: then commit that post's move in the project's repo as the project
does, or tell the owner it is not committed. On a post already approved or published it moves
nothing: then commit only that post's changed files in the content repo and push them, as approve
would. If approve stops or prints that the move is unsaved, show its line.

With a brief that is not `done` yet, set it to done once approve has run (the same script as in
"The brief", with `done`); its frontier then frees the posts it blocked.

The flow ends at the approved, rendered post. Dates, queue and publishing belong to the project:
say what `prepare_post` names as the next step, if it does, and stop. Never publish or upload
anything without an explicit yes.

## 9. One piece only

"Only the reel", "only the carousel", "only the image" and "only the caption" redo that piece
and nothing else.

- **No research and no post-writer.** `facts.json` and `copy.json` stay as they are, except the
  fields only that piece reads. Leave shared fields alone (for example, a hook or cover used
  by both the carousel and the image). If the request touches them, propose the whole flow.
- **The design only if the shape changes**: show only the scenes or slides that change; a render
  with today's texts (after a block changed, for example) skips it. The caption has no design.
- **Only the critiques of that piece**, and among them only those `page.preset.critiques`
  lists: `copywriter` on the changed fields (and `substance` if a fact or a claim changes);
  `reel-critic` and `director` only for the reel. No `find-meme` and no new images unless the
  request asks for them.
- **Render only the piece**: `reelforge render <id> reel|carousel|image|caption`. An explicit
  piece can be rendered even if it is absent from `page.formats`; `caption` skips the Renderer.
  The render refreshes `handoff.json` and leaves the other rendered pieces untouched.
- **With a brief**, the redo does not run the frontier and does not set the brief in progress:
  the post already exists. The brief's decisions still hold for the piece, and a departure from them is told and
  logged as in "The brief".
- At the approval, show the redone piece and what changed; then step 8.
