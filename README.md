# instagram-reel-forge

Reels first, also carousels and single-image posts.

The Instagram content engine: from `copy.json` (the texts) and `facts.json` (the facts, with their
sources) to [HyperFrames](https://www.npmjs.com/package/hyperframes) projects for the configured
formats: reel (MP4), carousel (JPEG slides) and single image (one JPEG). A full render also writes
the caption and Handoff. The command is `reelforge`.

The engine knows nothing about the project that uses it: the brand, the extra models and the
folders come from the project and its brand pack. The engine speaks English (code, docs, command
line, messages); the posts speak the content language the project chooses. A project pins the
engine as a dependency at a tag.

## Quickstart: render the bundled example

This CLI-only walkthrough needs no Claude Code, private brand assets, or AI-provider keys.
It uses the bundled fonts, sourced sample facts and copy; no image generation or voiceover
service is called. The resulting reel is fully silent; audio is optional and project-supplied.

**Prerequisites:** Python 3.14 or later, [uv](https://docs.astral.sh/uv/), Git,
Node.js/npm (`npx`), and FFmpeg (`ffmpeg` and `ffprobe`) on PATH. Use a POSIX shell for the
commands below. The first render needs network access to obtain the pinned HyperFrames npm
package and its browser/runtime dependencies; it is not an offline installation.

The commands below use the `v0.5.0` release. Keep `REELFORGE_REF` identical for the CLI,
example checkout, and optional plugin.

### 1. Install and obtain matching examples

Start outside any existing ReelForge project, in an empty working directory:

```sh
mkdir reelforge-demo && cd reelforge-demo
export REELFORGE_REF=v0.14.0
uv tool install "git+https://github.com/SpatariuRares/instagram-reel-forge@${REELFORGE_REF}"
reelforge --help
# If reelforge is not found: run uv tool update-shell, restart the shell, then retry.
git clone --branch "$REELFORGE_REF" --depth 1 \
  https://github.com/SpatariuRares/instagram-reel-forge.git engine
export ENGINE="$(pwd)/engine"
mkdir my-page && cd my-page
```

The installed command is independent of the checkout. The checkout provides `examples/`,
which is not a project to initialize in place. All remaining commands run in `my-page/`.
Do not use examples from `main` or `develop` with a different installed release.

### 2. Initialize, load facts, and add sample copy

```sh
reelforge init --language en --page-type educational --formats reel,carousel \
  --brand-from "$ENGINE/examples/brand" --post-type explainer \
  --facts-command "explainer=python3 '$ENGINE/examples/facts/from_file.py' '$ENGINE/examples/facts/facts.json'"
reelforge facts explainer compound-interest
cp "$ENGINE/examples/posts/compound-interest/copy.json" content/drafts/compound-interest/
reelforge check compound-interest
```

`init` writes `reelforge.toml` and copies the example Brand pack into `brand/`.
`facts` writes `content/drafts/compound-interest/facts.json`; the copy command puts
`copy.json` beside it. The optional speech-voice setup printed by `init` is not needed
for this no-voiceover example. The sample is illustrative content, not financial advice.

### 3. Produce real media and inspect the Handoff

```sh
reelforge fill compound-interest
reelforge render compound-interest
reelforge handoff compound-interest --json
ls out/compound-interest/
```

`fill` writes HyperFrames projects; it does **not** render media. `render` runs the real
renderer and writes these outputs under `out/compound-interest/`:

| Output | Purpose |
| --- | --- |
| `reel.mp4` | vertical 1080×1920 reel |
| `post-1.jpg` … `post-4.jpg` | 1080×1350 carousel cover and three slides |
| `caption.txt` | ready-to-copy caption |
| `handoff.json` | versioned publishing Handoff with absolute media/caption paths |

The live `handoff --json` result should have `ready: true` and `missing: []` after a
successful render. Open the MP4 and JPEGs to inspect them. Publishing is separate; this
walkthrough neither uploads content nor runs `approve` / `mark-published` (which can commit
and push content). See [Publishing boundary and Handoff](#publishing-boundary-and-handoff).

For your own page, replace the sample facts and copy and customize the Brand pack. The reference
below explains each layer. For code changes, see [Contributing](CONTRIBUTING.md).

## The three levels

| Level | Where | What it says |
| --- | --- | --- |
| **Engine** | this repo, the `reelforge` package | generic blocks, formats (reel, carousel and single image), the explainer model («explainer»), the meme model («meme»), the promotional one («promo») and the news-recap one («news-recap»), the text rules, composition, render and checks, the fixed texts of each content language |
| **Brand pack** | a project folder, with `brand.toml` | name and logo (optional), CSS tokens and fonts, effects and music, the presenter, the texts (hashtags, closing, phrases to avoid, voice), the project's blocks and models with their examples, the cover art, the extra fields of the facts, the project files the skills read (`[knowledge]`) |
| **Configuration** | `reelforge.toml`, at the project root | where content, renders, examples, brand pack and reference live; the names of the state folders; page type, content language and formats; the post types, each with its model and its source of facts |

The page type sits between the Engine and the brand pack: the Engine ships one **Page Type
Preset** per type (`src/reelforge/page_types/`), and the preset decides what gets produced.

`reelforge` finds `reelforge.toml` by walking up from the current folder; paths are relative to
that file. If the file or a field is missing, the command stops with one line and writes nothing.

### The configuration

```toml
python_path = ["social"]        # optional: the folders of the brand pack modules

[folders]
content = "social/content"      # copy.json and facts.json of the posts, one folder per state
renders = "social/out"          # HyperFrames projects and renders, regenerable
examples = "social/examples"    # trial posts (--example), never with the real posts
brand = "social/brand"          # the brand pack
reference = "social/reference"  # optional: the copy of the example projects

[states]                        # the folder names are yours
drafts = "drafts"
approved = "approved"
published = "published"

[page]
type = "educational"            # a Page Type Preset: what the page type switches, below
language = "en"                 # required: the content language of the posts, "en" or "it"
formats = ["reel", "carousel", "image"]  # optional: without, the formats of the preset
account = "my.page"           # optional: the Instagram account `reelforge record` writes

[post_types.explainer]          # optional: the post types
model = "explainer"
# facts_command = ["python3", "facts.py"]  # optional: writes the facts as JSON on stdout

[providers]                     # optional: the service that does each kind of work
speech = "elevenlabs"           # or "openai-compatible"
transcription = "openai-compatible"
images = "codex"                # or "openai-compatible", "agy", or a list: ["agy", "codex"]
renderer = "hyperframes"

[images.openai-compatible]      # only with images = "openai-compatible"
url = "http://localhost:8080"   # the address of the server, without /v1
model = "gpt-image-1"
key_env = "IMAGES_API_KEY"      # the name of the variable with the key, never the key
size = "1024x1024"              # optional: without it the server picks

[checks]                        # optional: project check commands run by `reelforge check`
commands = [["python3", "check.py"]]
after_render = [["python3", "layout.py"]]  # optional: run by `reelforge render` on the result
```

All the fields, with the allowed values: `src/reelforge/config.py`.

The optional `[checks]` table declares project-specific check commands (`commands`, a list of
non-empty string lists). After the engine rules pass, `reelforge check <post>` runs every
command in order from the project root without a shell, with `<post>` appended. All declared
commands always run: a non-zero exit counts as a failure (exit 1; the plugin hook blocks with
exit 2), while a command that cannot start or finish within the check timeout is reported on
stderr without blocking the writer (exit 3 when no check failed; the plugin hook prints it on stderr and
exits 0). When one check cannot start and another fails, both are reported and the failure still
blocks.

`after_render` (the same shape) declares the checks of the rendered post, such as a layout check
that opens the rendered carousel in a browser. Once `reelforge render` (or `deliver`, which renders
with it) has written the media of a post, it runs every command in order from the project root
without a shell, with the rendered folder of the post appended (`<renders>/<post>`, holding
`post-N.jpg`, `reel.mp4`, `image.jpg` and the projects `carousel/`, `reel/`, `image/`). A non-zero
exit stops the render with exit 1 and the output of every failing command; the rendered files stay
to look at. A command that cannot start or finish within 120 s (300 s across all of them) stops it
with exit 3. A render of the caption alone runs none, and `reelforge check` never runs them.

### What a page type switches

`[page] type` names a Page Type Preset of the Engine, and the preset switches what gets produced:

| | educational | meme | promotional | news-recap |
| --- | --- | --- | --- | --- |
| description | one subject explained per post: the hook opens a question, the slides answer it with sourced facts | one joke per post: a setup and its punchline on one image, with no facts to check | one offer per post: the hook opens on it, a checked proof holds it up, a call to action closes it | the week's news in one short recap whose length follows the news: 3 to 5 items, a headline and one line each, every one with its source |
| default model | `explainer` (texts and slides of copy.json) | `meme` (a setup and a punchline on one image) | `promo` (offer, proof, CTA) | `news-recap` (3 to 5 news items, each with its source) |
| default post type | `explainer`, with the default model | `meme`, with the default model | `promo`, with the default model | `news-recap`, with the default model |
| default formats | reel, carousel | image, reel | reel, carousel | reel, carousel |
| critiques | copywriter, substance, find-meme, director, reel-critic | copywriter, find-meme, director, reel-critic (no substance: a meme carries no facts) | copywriter, substance (claims must be checked), director, reel-critic | copywriter, substance (every item is sourced), director, reel-critic |
| copy rules | the hook asks a question or sets a contrast, answered further on; the post delivers what the hook promises, held up by `facts.json` | the hook is the punchline; the caption is short | a CTA is required in the caption; the proof's figures and sources are in `facts.json` | each item is a headline and one line, what happened; every item's source is in `facts.json` |
| main metric | `saves` | `shares` | `profile_visits` | `follows` |

The `promo` model is built like the explainer: its `copy.json` has `"format": "promo"`, `name`,
`hook`, `emoji`, `caption`, `reel_seconds` and three slides in place of `slides`, `offer`,
`proof` and `cta`, each a point (or an image) with the rules of the explainer's slides, so the
figures and the source of the proof must be among the research facts. The post is the cover, the
offer, the proof, the call to action and the closing block of the brand pack, in the carousel and
in the reel. `explainer`, `meme`, `promo` and `news-recap` are reserved: a brand pack model cannot take any
of them. The explainer model was called `spiegazione` before: a configuration still naming it
(`[post_types.*].model`, `[models].default`, `[preset].model`) stops with a one-line error that
gives the new name, and the example folder of the model is now `examples/explainer/`.

`reel_seconds`, in an explainer or a promo, is the most the reel may last. A post without a reel
among its formats (for example `"formats": ["carousel"]`) has no length: it needs no
`reel_seconds`, and `reelforge check` ignores one that is there.

The blocks have English names too: `who`, `cover`, `question`, `fact`, `photo`, `image`, `list`,
`number` and `point` (they were `chi`, `copertina`, `domanda`, `fatto`, `foto`, `immagine`,
`lista`, `numero` and `punto`). An old name in a slide's `kind` of copy.json or in `closing` of
brand.toml stops with a one-line error that gives the new one; a brand pack renames its own block
folders the same way (`blocks.RENAMED_BLOCKS` also lists `chiusura`, `dove`, `gancio` and `sito`).
The render-piece alias `immagine` of the CLI is unchanged.

The page types the engine accepts are its presets; another type stops every command with one
line naming the accepted ones. Without `page.formats` the preset's formats apply; with it, it
wins. `init` takes its default formats, post type and model from the preset, and
`reelforge init --help` lists the page types with their description. `reelforge info --json`
gives the resolved preset as `page.preset`: the skills read what to run from there. The brand
pack can override the fields of the preset that steer the skills with its `[preset]` table (see
[The brand pack](#the-brand-pack)).

A meme post has `"format": "meme"` in its `copy.json`, with `name`, `setup`, `hook` (the
punchline), `image` (the picture, with its lettering, next to `copy.json`) and `caption`. The
`meme` model makes it one image block (`image`), the setup on the line above the picture: the
image post and the carousel are that one slide, and the reel adds the closing block of the brand
pack.

The picture of an image block (a meme, or an `{"kind": "image"}` slide of an explainer) can be
animated: a GIF or an MP4, for example `"image": "meme.gif"`. In the carousel that slide becomes a
1080×1350 MP4, `post-N.mp4` in place of `post-N.jpg`: the slide as it looks still, title and
brand included, with the picture looping under the title, silent, in whole loops for at least 6
seconds and at most 15 (a 4.5 s GIF plays twice, 9 s). The reel and the image post show its first
frame. Only the `image` block takes an animated picture; crop a watermark out of the file before,
for example with `ffmpeg -i in.mp4 -vf crop=640:480:0:0 -an meme.mp4`. The render needs ffmpeg,
which it already uses for the stills.

A news recap has `"format": "news-recap"` in its `copy.json`, with `name`, `hook`, `emoji`,
`caption` and `news`, 3 to 5 news items, each with `headline`, `line` (one line on what happened)
and `source`, the URL of one of the research facts of `facts.json` (with a presenter, a `pose`
too). An item without its own `tag` is tagged with the site of its source. The `news-recap` model makes each item a point of the
explainer: the carousel is the cover, one slide per item and the closing block of the brand pack,
and the reel the same scenes. A news recap is short, but its length follows the news: there is no
`reel_seconds` and no fixed total, each item stays for its own reading time like any point. Fewer
than 3 or more than 5 items, or an item whose source is missing or not a text, stops the
composition naming `news` and the rule; a source not among the research facts stops it like any
point's. The example post
`examples/posts/week-in-review/` is one.

The `[providers]` table chooses one Provider per kind of work. Without the table, or without one
of its kinds, the kind takes the default shown above, so a project that never wrote it keeps
working. An unknown kind or name stops every command with one line naming the key and the
accepted values. `reelforge info` prints the resolved Providers, and `reelforge info --json` has
them under `"providers"` (`{"speech": "elevenlabs", …}`): the skills read them from there.

`reelforge provider` prints each kind with its Provider and the ones the engine knows.
`reelforge provider set <kind> <name>` changes one, without editing the file by hand:

```sh
reelforge provider set speech openai-compatible
```

It changes the line of that kind in `[providers]` or adds it (without the table, it adds the
table too), and leaves the rest of `reelforge.toml` byte-identical, comments included. It checks
the new file the way every command reads it before writing, and on any stop the file is
unchanged: an unknown kind or name stops with the accepted ones; a Provider that needs settings
the project does not have (today `images = "openai-compatible"` without
`[images.openai-compatible]`) stops with the table and the keys to add, since no other command
could load the project without them; `providers` written inline (`providers = {…}`) or as dotted
keys stops too: edit it by hand, or write it as a `[providers]` table. A kind whose line already
names that Provider changes nothing; a kind left out of the table gets its line even when the
Provider is its default. A new
Speech Provider also prints the section the brand pack voice file needs (`[elevenlabs]` or
`[openai-compatible]`, see `speech_voice` below).

The Image Provider draws the illustrations, the memes and the presenter sheets. `codex`, the
default, runs Codex logged in with your ChatGPT account, so no image is paid for through an API.
`agy` runs the Antigravity CLI (`agy -p --sandbox`, print mode in its sandbox, JSON answer)
logged in with your Google AI subscription, so its images spend that quota and no API: it gets
an empty folder with copies of the reference images, agy's built-in image tool saves the PNG
there, and a Google API key in the environment never reaches it. A missing `agy`, a logged-out
session (agy would wait for a browser login: the command stops at once), a used-up quota or a
run past ten minutes stops with one line naming it.
`openai-compatible` calls a server with the OpenAI images API: `POST <url>/v1/images/edits` with
the reference images, `POST <url>/v1/images/generations` without. It asks for no answer format,
which the gpt-image models refuse: the image comes back in base64 (`b64_json`, the only answer
of the gpt-image models) or as a link (`url`, the default of the dall-e models), which is then
downloaded. Its section `[images.openai-compatible]` is required only when it is chosen; without
it, or without one of its fields, every command stops with one line. The key is read from the
variable named by `key_env`, in the environment or in `.env.local` / `.env` at the project root
or in the main checkout of its git repository (so it works from a worktree), and is never
printed: `reelforge info` shows the settings and the variable's name under
`"provider_settings"`, never its value.

`providers.images` takes one name or a list in order of preference, like `["agy", "codex"]`:
the first draws by default, and `reelforge image` and `reelforge illustration` take
`--provider=<name>` to draw with another declared one for that run. A name not in the list stops
with one line, and a provider that fails never falls through to the next: run again with
`--provider` to use another. `--provider` given twice, or on another command, stops with one
line. Each declared provider with settings needs its section. `reelforge info --json` shows the
list under `"image_providers"`; `providers.images` is its first, and `"provider_settings"` has
the settings of the default under `"images"` and those of another declared one under
`"images.<name>"`. On a list, `reelforge provider set images <name>` makes `name` the default:
it moves to the front, the others keep their order, one not in the list is added in front, and
the list is written on one line.
`reelforge init` takes one Image Provider (`--images codex`, `agy` or `openai-compatible`); add
the others to the list in `reelforge.toml`.

The Engine builds a Scene Plan for each selected format: the reel's timed scenes, cuts, sounds
and Voiceover; the carousel's slides; or a single frame for `image`. The Renderer selected by
`providers.renderer` writes the projects under `<renders>/<post>/` (`reel/`, `carousel/` or
`image/`), checks them and produces the MP4 or JPEGs. The Engine then brings the MP4 to the social
level and checks its motion. `hyperframes`, the default and for now the only one, writes
[HyperFrames](https://www.npmjs.com/package/hyperframes) projects from the pages in
`src/reelforge/formats/` and the fragments of the blocks; how it mixes the sounds (their tracks)
is its own, in the `reel.json` of each block with sounds (`{"sounds": {"<id>": {"track": 5}}}`).

### The content language

`page.language` is required and has no default, so a project never gets posts in a language it
did not pick. It chooses the fixed texts the engine writes into a post: the swipe hint of the
covers, the label before a source («Source:», «Fonte:»), the default tags of the blocks, the labels
of the HyperFrames composition variables and the `lang` of the pages. They live in
`src/reelforge/language.py`, one table per language; a fragment asks for one with a
`{{text:<key>}}` placeholder. Adding a language is adding a table with the same keys
(`tests/test_language.py` checks they match).

The engine rules (word limits, reading time, figures only from the research, sources, phrases to
avoid of the brand pack) do not depend on the language. A brand pack rule that only makes sense
in one language (accents, spelling) reads it with `reelforge.api.language()`.

### The brand pack

`brand.toml` in the `folders.brand` folder. The required tables are `[identity]`, `[style]` (with
the two fonts, `display` and `body`) and `[texts]`; the others are optional: `[presenter]`,
`[blocks]`, `[models]` (with `examples`, one example post per brand pack model), `[cover]`,
`[facts]`, `[knowledge]` (see [For skills](#for-skills)), `[preset]`. A brand pack without
`[cover]` gets an empty cover art.

`[identity]` needs the `name`; the `mark` (the logo, an SVG with its viewBox) is optional. Without
it the brand slot of every block shows the name only and no logo is drawn, for example on a
faceless page whose identity is its presenter. A declared mark that is missing or is not an SVG
with its viewBox stops the render with one line.

`[preset]` tunes the Page Type Preset to the account without forking the Engine. It can set
`model`, `formats`, `critiques`, `copy_rules` and `metric` (see
[What a page type switches](#what-a-page-type-switches)). A field it sets replaces the Engine
value, and a list replaces the whole list. Every field it leaves out keeps the Engine value. The
`description` and the `post_type` are not among them: only `init` reads them, before the brand
pack exists, so they stay the Engine's:

```toml
[preset]
model = "card"                          # a brand pack model of [models]
critiques = ["copywriter", "director", "reel-critic"]
metric = "shares"
```

`reelforge info --json` gives the merged preset as `page.preset`, so no skill merges anything
itself. The preset's `model` is the model of a post without `format` in its `copy.json`, unless
the brand pack has a `[models] default`, which wins. A field `[preset]` cannot override, or a
value of the wrong kind, stops every command with one line naming it:

```text
/home/me/my-page/brand/brand.toml: preset.metrics is not a field of the Page Type Preset a brand pack overrides, which are model, formats, critiques, copy_rules, metric
```

`[presenter.talking]` lists the **talking poses** of each outfit: the poses that get mouth
patches for lip sync. It is optional, and a presenter without it loads as before. Each talking
pose must be one of `presenter.poses`, and its outfit folder must hold its fit file
`mouth-fit-<pose>.json` with its mouths (a fit file `reelforge eyelids` wrote before `reelforge
mouths` has none); otherwise every command stops with one line:

```toml
[presenter.talking]
base = ["explain", "point"]   # start with a few poses of one outfit
```

```text
/home/me/my-page/brand/brand.toml: presenter.talking.base: «explain» has no fit file /home/me/my-page/brand/presenter/base/mouth-fit-explain.json (cut its mouths with `reelforge mouths`)
```

`reelforge mouths <sheet> <outfit> <pose>` (extra `outfit`: numpy and Pillow) writes that fit
file from a **mouth sheet** of the pose. The sheet is a 4×2 grid of equal cells on pure white,
one head per cell, at the angle of the pose (not front-facing), in this order:

```text
neutral   closed   small   open
wide      round    fv      (empty)
```

Prompt guidance for the Image Provider (keep it in the `presenter_prompts` file): "A 4×2 grid of
the same character's head, identical size and position in every cell, wide white gutters, pure
white #FFFFFF background, no text, no shadows. Draw the head exactly as in the attached pose: same
angle, same tilt, same direction of the eyes (not front-facing). Cell 1: the neutral face of the
pose exactly as drawn. Keep exactly the same colors as the attached pose: same skin tone, same
hair color, same clothes colors; do not recolor or relight anything. Cells 2-7 keep the neutral
face and change ONLY the mouth: 2 closed (M, B, P), 3 slightly open, 4 open (A), 5 wide with the
teeth (E), 6 round (O, U), 7 top teeth on the lower lip (F, V). Cell 8 empty." Attach the pose PNG
as the reference. A recolored face is carried into the patches, so keep that colors line.

The head of the pose must show open eyes and a free mouth: a pose with the eyes closed or a hand
on the face does not fit (match stays around 0.5), so it is not a talking pose.

The command aligns the heads, takes the window where the mouths differ from the neutral one, finds
the neutral head on the pose, and writes into the outfit folder the six patches
`mouths/<pose>/<viseme>.png` (RGBA, feathered, skin-matched, at the pose's scale), the fit file
`mouth-fit-<pose>.json` (each patch's `file`, `x`, `y`, `w`, `h` in pixels of the pose PNG as it
is on disk, plus `scale`, `match` and the `head` box), and keeps the sheet as
`mouth-sheet-<pose>.<ext>` to redo the cut. Like `foglio.*` and `espressioni-*`, mouth sheets and
fit files are not copied into the reel project; the patches are. It stops with one line on a pose
that is not among `presenter.poses`, a sheet that is not an image, an empty cell, or a neutral head
it cannot find on the pose.

`reelforge eyelids <sheet> <outfit> <pose>` (extra `outfit`) gives a talking pose its blinks. It
reads an **eyelid sheet** of the pose, a 2×1 grid of equal cells on pure white:

```text
neutral   blink
```

Prompt guidance for the Image Provider (keep it in the `presenter_prompts` file too): "A 2×1 grid
of the same character's head, identical size and position in both cells, wide white gutters, pure
white #FFFFFF background, no text, no shadows. Draw the head exactly as in the attached pose: same
angle, same tilt, same direction of the eyes (not front-facing). Cell 1: the neutral face of the
pose exactly as drawn, eyes open. Cell 2: the same face with ONLY the eyes closed, relaxed,
nothing else changed. Keep exactly the same colors as the attached pose: same skin tone, same hair
color, same clothes colors; do not recolor or relight anything. Draw the head small, centered in
its cell, at the same scale as in a 4×2 grid, with plenty of white around it." Attach the pose PNG
as the reference. Without the scale line the two wide cells get a huge head and the fit fails.

The command takes the window where the closed eyes differ from the neutral head, finds the neutral
head on the pose the way `mouths` does, writes the patch `eyelids/<pose>.png` (RGBA, feathered,
at the pose's scale) and adds it to the fit file of the pose under `eyelids` (`file`, `sheet`,
`scale`, `match`, `x`, `y`, `w`, `h` in pose pixels), keeping its mouths; `mouths` keeps the
eyelids in turn. The sheet stays as `eyelid-sheet-<pose>.<ext>` and, like the mouth sheets, is not
copied into the reel project; the patch is. It stops with one line on a pose that is not among
`presenter.poses`, a sheet that is not an image, an empty cell, or a neutral head it cannot find on
the pose. A talking pose without eyelids does not blink.

`reelforge import-mascot <mascot folder> <outfit> [--force]` (extra `outfit`) makes an outfit
from a [Talking Explainer](https://github.com/brewed-ops/talking-explainer) mascot folder
instead of drawing and cutting the sheets, and spends no Image Provider credits. It reads
`poses/<pose>.png`, the optional blink frames `poses/<pose>-blink.png`, the six mouth patches
`mouths/<pose>/<viseme>.png`, `mouth-fit.json` (`{pose: {x, y, w, h, score}}`) and
`blink-fit.json` (`{pose: {x, y, scale, score, blink}}`), and writes into
`<presenter folder>/<outfit>/` every pose PNG as it is and, for each talking pose, its mouth
patches as they are (at the window of `mouth-fit.json`; a patch the size of the whole pose is cut
to its opaque box), its eyelid patch `eyelids/<pose>.png` (where the blink frame differs from the
pose inside the head of `blink-fit.json`, feathered and clamped to the pose like `eyelids`) and
its fit file `mouth-fit-<pose>.json` (`match` is the Talking Explainer `score`). The head is at
the `x`, `y` of `blink-fit.json`, the size of `faces/blink.png` (or `faces/neutral.png`) times its
`scale`; without those faces, the size of the pose times its `scale`. A talking pose
needs mouths and eyelids: a pose without mouths (like `walk`), without a blink frame or with a
fit score under the `match` floor of `mouths` (0.5) is imported plain, without a fit file. The
command prints what each pose became and the values to paste into `brand.toml`, which it never
edits:

```text
talking: explain (mouths and eyelids)
plain: point (no blink frame)
plain: walk (no mouths)
expressions: blink, happy, neutral, thinking
fx: coffee-ring, confetti, question, sparkle-burst, steam in brand/fx
sources: brand/presenter/base-source

# paste into brand.toml, beside folder and base_outfit:
[presenter]
poses = ["explain", "point", "walk"]
expressions = [["blink", "happy", "neutral", "thinking"]]

[presenter.talking]
base = ["explain"]
```

It also brings over the rest of the mascot. The faces `faces/<name>.png` become expressions of
the outfit, one PNG each under its name (the mouth faces `faces/mouth-<viseme>.png` are left
out), and the summary prints the `expressions` value to paste. The effect stickers
`fx/<name>.png` (steam, sparkle burst, coffee ring, question, confetti) go into `fx/` beside the
presenter folder. The sources of the cut (the files at the top of the mascot folder: original
sheets, `manifest.json`, `mouth-fit.json`, `blink-fit.json`, the review images; and the blink
frames `poses/<pose>-blink.png`) are kept in `<outfit>-source/` beside the outfit folder. For an
imported pose the `sheet` fields of the fit file name that kept source, not a Mouth or Eyelid
sheet, as a path relative to the outfit folder (`../<outfit>-source/mouth-fit.json`,
`../<outfit>-source/poses/<pose>-blink.png`). The full Talking Explainer license, with its
exceptions (the demo presenter artwork is not MIT), goes with the imported files as
`LICENSE-talking-explainer.txt` in the outfit folder, in `fx/` and in `<outfit>-source/`. A mascot without `faces/` or `fx/` still imports, and the summary
says so (`expressions: none (the mascot has no faces/)`, `fx: none (the mascot has no fx/)`).

It stops with one line, writing nothing, on an outfit folder that already exists (unless
`--force`), on a mascot missing a pose PNG, a mouth patch or the fit entry of a pose, and on a
blink frame that is not the size of its pose or whose eyes do not differ from it: the import is
built in a staging folder and moved into place only when all of it is there. With `--force` the
new outfit folder and `<outfit>-source/` replace the earlier ones, so no pose, patch or source of
an earlier import stays; the stickers are added to `fx/`, which the outfits share.

A brand pack block has the same contract as an Engine block: a folder with `BLOCK` in
`__init__.py` and its templates in a folder named after the Renderer, `hyperframes/`.
Use `data-block="<block name>"` on the template root and `<!-- brand -->` for the brand slot
(the older `<!-- marchio -->` still works). Declare sounds as `Sound(...)` items of
`BLOCK.sounds` and give them tracks in `reel.json`; keep `<audio>` out of the templates.

A standalone image uses the block's carousel templates by default. Add `image.html` or
`image.css` in `hyperframes/` to override either file independently. A brand pack model
(`MODEL` in a Python file) uses its first carousel slide for the image unless it supplies
`Model.image` to choose a different one. For a reel, `music_after_cuts=True` mixes the music
after the whooshes of the cuts, as the explainer does.

```text
<folders.brand>/blocks/closing/
  __init__.py          # BLOCK: rules, measures, sounds
  hyperframes/         # the templates of the HyperFrames Renderer
    carousel.html  carousel.css  reel.html  reel.css  reel.js  reel.json
    image.html     image.css    # optional standalone-image overrides
```

**Breaking changes** for brand packs written before the Renderer boundary. There is no fallback:
each stops every command with one line that names the file and what to change.

- The templates used to sit next to `__init__.py`. The move, from the block's folder, whatever
  templates it has (a block only in the reel has no `carousel.*`):

  ```sh
  mkdir hyperframes && find . -maxdepth 1 \( -name 'carousel.*' -o -name 'reel.*' -o -name 'image.*' \) \
    -exec git mv {} hyperframes/ \;
  ```

- A block whose `sounds` is still a function: list its `Sound(...)` items, with `offsets=` for
  the times that follow the scene. A template with an `<audio>`: declare the sound in
  `BLOCK.sounds` instead.
- A block with sounds needs `hyperframes/reel.json` with the track of each sound:
  `{"sounds": {"<id>": {"track": <n>}}}`.
- A model no longer takes `music_track=` or `cut_track=` (they were HyperFrames tracks): drop
  them, and write `music_after_cuts=True` if the music was on a track above that of the cuts (the
  explainer's 4).

All the fields: `src/reelforge/brand.py` and `src/reelforge/brand_texts.py`. A minimal brand pack
is the test one, in `tests/fixture/brand/`; a documented one, with real fonts and no presenter,
is in [`examples/brand/`](examples/README.md).

### Brand pack modules

A brand pack can name Python modules of its own: `[cover] art` (a module with `art()`) and
`[texts] rules` (modules with `hashtags()` or `caption_problems()`). The engine imports them, so
they must be importable by the interpreter that runs `reelforge`. With a plain `uv tool install`
of the engine they are not: list their folders in `python_path` of `reelforge.toml`, relative to
the project root.

```toml
python_path = ["social"]        # social/auxio/cover.py is the module auxio.cover
```

The folders go in front of the module path, in the order given, before the brand pack is loaded,
for every command and for the plugin hook, with no editable install and nothing on PATH. Only the
folders listed are added: neither the brand pack folder nor the project root is added on its own.
A `python_path` that is not a list of folders, or a folder that does not exist, stops every
command with one line that names it. Without `python_path` the modules must already be importable
(installed next to the engine), or the command stops with "a module that cannot be imported".
That error, the same for `[cover] art` and `[texts] rules`, names the module, the original import
error and the folders searched, the `python_path` ones first.

## From init to the first post

`reelforge init` writes `reelforge.toml` and a brand pack skeleton in the current folder from
answers given as flags or as a JSON file (`--answers <file>`): content language, page type
(its preset gives the default formats and post type), formats, name and mark (optional), tokens and fonts, presenter yes or no, post types and their source of
facts, voice, and the Provider of each kind of work (`providers`, or `--speech`,
`--transcription`, `--images`, `--renderer`). The `init` skill of the plugin asks these questions
one at a time and calls it. On a project that already has a `reelforge.toml` (here or above)
init prints it and changes no file; if a file it would write exists, or an answer is wrong, it
stops with the reason and writes nothing. Without a mark, init writes no `mark` key and no
placeholder logo. What the answers did not give (fonts, presenter
poses, the section of the voice file for the chosen Speech Provider) comes back as a to-do list.

init always writes the whole `[providers]` table, every kind with its default unless answered. An
unknown kind or name stops with the same line `reelforge.toml` loading gives. With
`--images openai-compatible` it also takes the settings of that Image Provider (`images_settings`,
or `--images-url`, `--images-model`, `--images-key-env` and the optional `--images-size`) and
writes `[images.openai-compatible]`; without the required ones it stops naming them, and a
setting that is empty or not a string stops naming the key. A `--images` flag that chooses
another Image Provider than the answers file drops the file's `images_settings`, which belong to
the file's choice.
All the answers: the docstring of `src/reelforge/init.py`.

```sh
mkdir my-page && cd my-page
reelforge init --language en --name "My Page" --formats reel,carousel \
  --background "#ffffff" --text "#111111" --accent "#ff6600" \
  --display-family "Space Grotesk" --display-file ~/fonts/space-grotesk.woff2 --display-weight "300 700" \
  --body-family "Inter" --body-file ~/fonts/inter.woff2 --body-weight "100 900" \
  --no-presenter --post-type explainer --voice "Short sentences, second person."
reelforge info                     # the resolved project
reelforge facts explainer <id>     # facts.json among the drafts, from the source of the type
# write copy.json next to it (the skills of the plugin do it), then
reelforge fill <id>                # the HyperFrames projects for the configured formats
reelforge render <id>              # the configured media, caption and Handoff
```

To try the engine with nothing else, `--brand-from <engine>/examples/brand` copies the example
brand pack instead of the skeleton, and the example source of facts reads them from a local file:
[`examples/README.md`](examples/README.md) has the whole path to a first post.

## Usage

```sh
# Install first with the shared release pin in the Quickstart.
reelforge                     # the list of the commands
reelforge --help              # the same list, exit 0, from any folder (also <command> --help)
reelforge init [answers…]     # a new project here, from the answers (see above)
reelforge info [--json]       # the resolved project, for people or for skills
reelforge provider            # each kind of work with its Provider and the known ones
reelforge provider set <kind> <name>  # changes the Provider of a kind (see "The configuration")
reelforge check <post>        # the rules on copy.json and facts.json, plus [checks]
reelforge montage assemble <post>  # a montage reel: the cuts of cuts.json from the footage
                              # folder into <renders>/<post>/montage/footage.mp4, the cut audio
                              # cleaned into voices/voice.wav (see "Montage footage")
reelforge montage silences <post> [--json]  # the speech ranges of each clip, writes nothing
reelforge fill <post>         # projects for the post formats (reel, carousel, image) in <renders>/<post>/
reelforge render <post>       # media for the post formats, plus caption.txt and handoff.json
reelforge render <post> reel|carousel|image|caption  # only that piece (even when not configured);
                              # refresh handoff.json, including for caption-only renders
reelforge sync                # preview examples in the configured formats, <renders>/preview/
reelforge reference           # rewrite the reference examples in the configured formats
reelforge facts <type> <id>   # facts.json from the source of the post type
reelforge approve <post>      # drafts → approved, with commit and push in the content repo
reelforge mark-published <post>  # → published, with commit and push
                              # content/ not a git repo of its own (a plain folder, or a folder
                              # inside the project's repo): they only move the post and print
                              # "not committed: …"; commit it by hand
reelforge deliver <post> [--force] [--json]  # checked delivery: slides, caption, preview, ZIP
reelforge record <post> --url=<permalink> --date=YYYY-MM-DD [--account=<handle>] [--formats=a,b] [--json]
                              # a post published by hand, recorded locally (no git, no network)
reelforge handoff <post> [--json]      # live Handoff contract for one post, with state and readiness
reelforge handoff --approved [--json]  # live Handoff contract for every approved post
reelforge motion|loudness <reel.mp4>  # the motion or the loudness of a reel
reelforge illustration <name> "<subject>"  # an illustration with the project's Image
                              # Provider, among the drafts
reelforge image sheets|memes|illustrations <name> <prompt.txt> [references…]
                              # the same, any image
reelforge outfit <sheet> <name>       # (extra `outfit`) the cut-out poses of a sheet
reelforge expressions <sheet> <outfit> <1-4>
reelforge mouths <sheet> <outfit> <pose>  # (extra `outfit`) the mouth patches of a talking pose
reelforge eyelids <sheet> <outfit> <pose>  # (extra `outfit`) the eyelid patch of a talking pose
reelforge import-mascot <mascot folder> <outfit> [--force]  # (extra `outfit`) a Talking
                              # Explainer mascot as an outfit, with its talking poses,
                              # expressions, fx stickers and sources
reelforge presenter-track <post>  # (extra `outfit`) after the final audio: the presenter track
                              # (visemes and talking bob) from voice.wav, for render
```

The command names of the first release still work as aliases: `riferimento` (reference),
`livello` (loudness), `illustrazione` (illustration), `immagine` (image, with the kinds `fogli`,
`meme`, `illustrazioni`), `espressioni` (expressions), and the option `--esempio` (`--example`).
In the render-piece position, `carosello`, `immagine` and `didascalia` are aliases for `carousel`,
`image` and `caption`, respectively.

Full renders produce only the media selected by the formats of the post: `reel.mp4` for `reel`,
`post-N.jpg` slides for `carousel` (`post-N.mp4` for an animated slide), and `image.jpg` for
`image`. Caption and Handoff are always
written; media from previous renders of other formats stays in place.

### Montage footage

A montage reel is cut from the author's own footage. The clips live outside the post folder, in
the folder `footage` of copy.json names (relative to the project root, e.g. `media/<post>/`), so
the delivery fingerprint never hashes them. `<post>/cuts.json` lists the cuts in order:

```json
[{"clip": "take4.mov", "in": 0.0, "out": 5.8},
 {"clip": "take4.mov", "in": 5.9, "out": 16.62, "zoom": 1.12, "focus": [0.45, 0.47]}]
```

`zoom` (default 1.0) punches in, cropping the largest 9:16 window around `focus` (x, y from 0
to 1, default `[0.5, 0.5]`). `reelforge montage assemble <post>` writes
`<renders>/<post>/montage/footage.mp4` (1080×1920, 30 fps, H.264 yuv420p, AAC; each cut rounded
to whole frames, 12 ms audio fades at each cut, HLG and PQ sources tone-mapped to SDR bt709) and
`<post>/voices/voice.wav` (the cut audio, 48 kHz mono, with an 80 Hz highpass, light denoise and
compression). It encodes again only when cuts.json, a clip (size and mtime) or the engine version
change, and stops, encoding nothing, when a clip is missing, `in` is not before `out`, `out` is
past the end of its clip, `zoom` is under 1 or `focus` is outside 0-1:

```text
my-reel: cut 3 (take4.mov): out 97.2 is past the end of the clip (95.50 s)
```

`reelforge montage silences <post> [--json]` prints, for each clip of the footage folder, the
speech ranges `silencedetect` finds (under -38 dB for 0.32 s; 0.07 s before the voice, 0.10 s
after, gaps under 0.06 s merged): the raw material of a cuts.json. It writes nothing.

The copy.json of a montage reel has `"format": "montage"` and `"formats": ["reel"]` (a montage
makes only the reel):

```json
{"format": "montage", "formats": ["reel"], "footage": "media/my-reel/", "caption": "…",
 "cover_at": 2.4, "opener": {"until": "sta"},
 "inserts": [{"at": "lunedì", "seconds": 3, "image": "shots/launch.jpg", "kind": "panel",
              "zoom": {"x": 0.3, "y": 0.2, "scale": 1.2},
              "source": "https://www.anthropic.com/news/…"}]}
```

- `cover_at`: the second of the cut timeline used as the cover (default 0).
- `opener`: a voice-message bubble over the camera until that word.
- `inserts`: images of the post folder anchored to a word, for `seconds`; `panel` covers the
  camera, `card` floats over it; `zoom` eases toward a point; `source` is a research url of
  facts.json when the image shows a fact. Inserts must not overlap.
- A word ref is `"<word>"` (its first occurrence) or `"<word>#<n>"` (the n-th) in
  `<post>/words.json`, the spoken words on the cut timeline (`[{"word", "start", "end"}]`),
  matched without case or punctuation. The Engine never transcribes: a skill writes words.json
  and the author corrects it. The Engine writes `voices/timings.json` from it.

The render needs `reelforge montage assemble` first. HyperFrames plays footage.mp4 muted under the
cleaned voice.wav, draws the captions word by word (up to 3 words or 15 characters, the spoken
word highlighted, between 220 px from the top and 370 px from the bottom) and the overlays, and
the reel is mixed at -14 LUFS (the other models at -15). `reelforge check` stops on a missing or
malformed cuts.json or words.json, a cut outside its clip, a word ref that matches no word, a
missing insert image, overlapping inserts, a `source` that is not in facts.json, and the caption
rules of every model.

### Delivering a post

`reelforge deliver <post>` prepares a delivery to open with one command, without publishing:

```sh
$ reelforge deliver skydive
skydive: delivery ready (rendered again: carousel, caption)
folder: /home/me/page/out/skydive/delivery
slides: 9
preview: /home/me/page/out/skydive/delivery/preview.html
zip: /home/me/page/out/skydive/delivery/skydive.zip
$ open out/skydive/delivery/preview.html
```

It runs the rules (as `check`), renders again only what changed or is missing, then checks the
carousel slides for order (`post-1.jpg` … `post-N.jpg`), number (the slides of the post, no extra
file) and size (JPEG frame against the `data-width`/`data-height` of the carousel template) before
writing `delivery/`: `slides/01.jpg` …, `caption.txt`, the reel or image if the post has them,
`preview.html` (one self-contained page with every slide and the caption) and `<post>.zip`.
`--json` prints the absolute path of every file, each checked to exist.

The render is reused while the post folder (texts, facts, logos), the brand pack, `reelforge.toml`,
the engine templates and the engine version are unchanged and the rendered files match their
hashes in `<renders>/<post>/delivery.json`. A changed source renders the whole post again; a
deleted or altered slide renders only the carousel. `--force` renders everything again.

Every render of the carousel (`render`, `deliver`) caches each slide in `<renders>/<post>/carousel/.slides/`
under a key: the slide's own fields, its block, its number of the total and its time, the post's
other drawn fields (the hook, the name: a template may show them on any slide), the files of the
post but `copy.json`, the brand pack, the engine and the Renderer. The Renderer takes only the
slides whose key changed: a new text on slide 3 renders slide 3, a new caption no slide, a new hook
or logo every slide. `deliver --force` empties the cache first.

### Recording a post published by hand

`reelforge record` registers a post that is already on Instagram without any remote effect: no
network, no commit or push, no Instagram call.

```sh
reelforge record skydive --url https://www.instagram.com/p/EXAMPLE/ --date 2026-12-16 --account=my.page
```

It checks the permalink (made canonical: `https://www.instagram.com/p/<code>/` or `/reel/<code>/`),
the date (`YYYY-MM-DD`), the account (`--account`, or `page.account` of `reelforge.toml`) and the
formats (`--formats=carousel,reel`, or those of the post), then writes `publication.json` beside
`copy.json` and moves the whole post folder, logos and graphics files included, to
`content/<published>/<post>/`. When a variant of the reader test was picked (`choice.json`), the
first record adds `reader_test` to `publication.json`: the variant, the revision of its text, and
from the decision `below_threshold`, `reason`, `by`, `score`, `scores` and `thresholds`, with
`simulated: true`. Running it again with
the same data does nothing; other data for a
recorded post, or a permalink already recorded for another post, stops with the reason and keeps
the original file. `handoff` shows the record as `publication` (and `published: <url> on <date> by
<account>` in the text summary). `mark-published` stays the command that moves and also commits and
pushes.

### Layout variants of a block

A brand pack can declare layout variants for a block, so its slides do not all share one
composition. Each variant names the slide fields it needs:

```toml
# brand.toml
[layouts.point]
number = { needs = ["value"] }   # a big figure
hero = { needs = ["image"] }     # a large illustration under the header
split = {}
quote = {}
```

A slide picks one with `layout` in `copy.json` (`{"title": "…", "value": "73%", "label": "…",
"source": "…", "layout": "number"}`). `check` stops on a layout that is not declared for the
slide's block, on a block without `[layouts.<block>]`, and on a layout missing a field it needs,
naming the slide. The fill writes it as `data-layout` on the root element of the block, in the
carousel and in the reel, and the brand pack's CSS draws it:
`[data-block="point"][data-layout="number"] .card { … }`. The engine draws no variant: without
that CSS a layout changes nothing. `reelforge info --json` lists them as `brand.layouts`, for
the writer.

A brand pack that wants varied carousels asks for a minimum of compositions, a block with its
layout, among the slides:

```toml
# brand.toml
[variety]
compositions = 3   # e.g. point, point/number and image
```

`check`, `fill` and `render` stop before the render when the slides of a post that makes a
carousel use fewer, naming those they use (`the carousel uses 2 compositions (point,
point/split), the brand pack asks for at least 3 …`). It reads only `kind` and `layout` of the
slides in `copy.json`; `reelforge info --json` gives it as `brand.min_compositions`.

**Checking the layout before the export.** `reelforge fill <post>` writes the carousel project,
`<renders>/<post>/carousel/index.html` with its fonts and assets, without exporting a single
image: a project layout check can open that page in a browser, wait for the fonts and report
overlapping elements by slide, then `reelforge render <post>` exports only once it passes. The
`after_render` check stays the final one at phone size. A sketch with Playwright (the project's,
not the engine's):

```python
# layout_check.py <renders>/<post>/carousel: overlapping texts, figures and images per slide
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

PAGE = """() => [...document.querySelectorAll('.slide')].map((slide, n) => {
  const boxes = [...slide.querySelectorAll('h1, h2, p, li, img, .figure, .bubble')]
    .map(e => [e.className || e.tagName, e.getBoundingClientRect()]);
  const hits = [];
  boxes.forEach(([a, r], i) => boxes.slice(i + 1).forEach(([b, q]) => {
    if (r.left < q.right && q.left < r.right && r.top < q.bottom && q.top < r.bottom
        && !(r.left >= q.left && r.right <= q.right && r.top >= q.top && r.bottom <= q.bottom)
        && !(q.left >= r.left && q.right <= r.right && q.top >= r.top && q.bottom <= r.bottom))
      hits.push(`${a} over ${b}`);
  }));
  return hits.length ? `slide ${n + 1}: ${hits.join(', ')}` : null;
}).filter(Boolean)"""

with sync_playwright() as play:
    page = play.chromium.launch().new_page()
    page.goto((Path(sys.argv[1]) / "index.html").resolve().as_uri())
    page.evaluate("document.fonts.ready")
    problems = page.evaluate(PAGE)
print("\n".join(problems) or "no overlaps")
sys.exit(1 if problems else 0)
```

```sh
reelforge fill skydive && python3 layout_check.py out/skydive/carousel && reelforge render skydive
```

It catches a long cover hook running into the presenter, a bubble over the text or an image
over a figure before any export; nested elements (a text inside its card) do not count.

### Three.js models of the brand pack

A brand pack can keep its 3D objects as Three.js models, written once and placed by id in any
post: a slide of kind `scene3d` lists the instances it shows, and the engine draws them live in
the HyperFrames page, so no PNG has to be exported for each pose or expression. The code of the
models stays in the brand pack; the post holds only data.

```toml
# brand.toml
[three]
folder = "brand/three"                    # the models and the modules they share, copied whole
                                          # (but node_modules) into the render
catalog = "catalog.json"                  # optional, relative to folder
library = "brand/three/node_modules/three/build/three.module.min.js"
stage = "studio/lights"                   # optional: a module of imports with illuminate(scene)

[three.imports]                           # the bare names the modules import, files of folder
"studio/lights" = "lights.mjs"
```

The catalog is a JSON list, one entry per model; keys the engine does not read stay for the
brand's own tools:

```json
[{"id": "robot", "revision": 3, "source": "robot.mjs",
  "defaults": {"expression": "neutro", "gaze": 0, "face": {"pupil": 50}},
  "limits": {"gaze": [-30, 30], "face.pupil": [0, 100]},
  "values": {"expression": ["neutro", "felice", "sorpreso"]}}]
```

A model module exports `createModel(controls)` and returns `{root, update(controls)}`: `root` a
`THREE.Object3D`, `update` a partial set of controls. A model has no clock of its own: what it
shows depends only on its controls, so the engine can draw any frame on its own, in any order.
`reelforge three check` lists the models with their revision and controls; `reelforge three
preview robot expression=felice gaze=15` writes a transparent still of one model as
`<renders>/three/robot.png`, after checking the controls against the catalog. The
`three-model` skill walks through creating a model or registering one the brand already has.

**Carousel (and standalone image): a still.** The slide shows the frame at `at` seconds (0
when absent). As the first slide it is the cover, with the post tag and the swipe hint:

```json
{"kind": "scene3d", "title": "Il robot", "at": 0.5,
 "instances": [
   {"id": "hero", "model": "robot", "position": [-200, 0, 0], "scale": 0.7,
    "controls": {"expression": "felice"}},
   {"id": "seal", "model": "stamp", "position": [260, 120, 0], "rotation": [20, 0, 0]}]}
```

**Reel: an animation.** The same slide plays its keyframes; the scene lasts `seconds` (1 to 20)
or the last keyframe plus one second, at least 4. Numbers move in a straight line between two
keyframes, other values switch at theirs, and the frame at a time is the still of a slide with
that `at`:

```json
{"kind": "scene3d", "title": "Lo sguardo",
 "instances": [
   {"id": "hero", "model": "robot", "position": [-230, 0, 0],
    "controls": {"expression": "neutro", "face": {"pupil": 80}},
    "keyframes": [{"time": 0, "controls": {"gaze": -15}},
                  {"time": 1, "controls": {"gaze": 15}}]},
   {"id": "sidekick", "model": "robot", "position": [230, 0, 0], "scale": 0.8,
    "controls": {"expression": "sorpreso"}}]}
```

Each instance is a model of its own: the same model can appear more than once and one instance
never changes another. `position` is in pixels from the centre of the scene (y up), `rotation`
in degrees around x, y and z. `check`, `fill`, `render` and `deliver` stop before the render on
an unknown model or control, a value outside its limits or values, or keyframes out of order,
naming the slide, the instance and the field (`slide 3 (Lo sguardo): instance «hero»,
keyframes[1].controls.gaze: 45 is outside -30..30`). The canvas is transparent: the slide's
background is seen around the models. A change of the library or of any file of the folder (a
model, a shared module, a material, a texture) renders a delivered post again. A post without a
3D scene gets no import map, runtime or models: its pages are written exactly as before.

### Reader test

A page can choose the text of a carousel after seeing what its ideal reader understood, before
spending a render on it. Agents write several text variants of the same post; a fresh agent per
variant and per profile reads each one as the ideal follower; the engine checks the variants,
keeps the readings, scores and ranks them, zips the finalists and puts the one the owner picks in
the post. It is optional: without `[reader_test]` nothing changes.

```toml
# reelforge.toml
[reader_test]
variants = 10
criteria = ["clear", "useful", "new", "concrete", "worth saving"]
scale = { min = 0, max = 2, step = 0.5 }
threshold = 8                 # a finalist scores strictly more
compare = "sum"               # optional: "sum" (default) or "mean"
readings = 1                  # optional: fresh readers per variant and profile (1)
aggregate = "mean"            # optional: their scores into one: first, mean, median, min
language = "it"               # optional: the reading language, else page.language
hidden = ["note"]             # optional: slide fields no reader sees

[reader_test.profiles.dev-senior]   # one table per ideal reader of the page
file = "readers/dev-senior.md"

[reader_test.profiles.dev-junior]
file = "readers/dev-junior.md"
criteria = ["clear", "doable"]      # optional: its own grid, scale, threshold, compare,
                                    # readings, aggregate
threshold = 3
```

A Post brief changes them for one post with a `[reader_test]` table at the end of its header:
`profiles = ["dev-junior"]` picks the readers (without it, every profile), and `variants`,
`criteria`, `scale`, `threshold`, `compare`, `readings`, `aggregate` and `language` win over the profile's and the
page's. The `reader-profile` skill writes a profile from the owner's answers; the `prepare-post`
skill runs the test (its `reader-test.md`). The commands:

```sh
reelforge variants check skydive        # the effective settings, then each variant
reelforge variants record skydive 03 dev-junior reply.json   # one reader's answer
reelforge variants record skydive 03 dev-junior more.json --opinion   # shown, never counted
reelforge variants rank skydive         # the finalists and finalists.zip
reelforge variants pick skydive 04      # «la 04»: into the post's copy.json
reelforge variants pick astra 05 --below "the new cover" --by spati   # under the threshold
reelforge variants unpick skydive       # the choice undone, the text kept
```

Everything lives in `<renders>/<post>/variants/`: the agents write `01/copy.json`, `02/`, …;
`check` checks each one with the rules of `reelforge check` and against exact duplicates of
visible text, writes what its reader sees (`reader.json`: the cover's `tag_hook` and `hook`,
then every slide in order with its visible fields, numbers, labels and bubbles included; never
the caption, the sources, the images, the layout or the `hidden` fields) and the whole request
to a fresh reader of each profile (`01/<profile>.md`: the profile, the reading instructions and
that JSON, with no threshold), then lists the readings still missing. A reader answers with a
JSON reading: what they would tell a colleague (`story`), one score per criterion, the main
`doubt` and its slide (`doubt_slide`, the cover is 1). `record` keeps it only when every score is
on the scale; otherwise the reading stays missing and only those readers run again.

Each reading is kept under the hash of the text read, the profile and its grid: a variant changed
after the reading, or a changed profile or grid, needs a new one, and the old one stays with the
old text. A profile with `readings = 2` or more asks that many fresh readers of the same text
(`01.<profile>.<key>.r2.json`, …); `check` says how many are missing, and `rank` combines their
scores as `aggregate` says (`first`, `mean`, `median` or `min`). Once a profile has every reading
it asks, `record` stops instead of replacing one: a better score never comes from reading again.
`--opinion` keeps one more reader's view (`….o1.json`), shown by `rank` and in its JSON
(`opinions`), never in the score. `readings` and `aggregate` are not part of the reading's key:
changing them ranks the readings already recorded again (with `readings = 1`, the first only). `rank` sums (or averages) each grid, keeps the variants strictly above the threshold of
**every** profile and orders them by their score (with several profiles, the lowest share of
each profile's maximum), then by id; it prints for each finalist the hook, the scores, what each
reader understood, the main doubt and its `copy.json`, and writes `finalists.zip` with the
finalists alone. With no finalist it prints the recurring problems (each criterion's mean and the
slides the doubts fall on) and exits 1: the post stops before the render, and the threshold
stays. Simulated readers are neither feedback from real people nor a forecast of saves, and
`rank` says so.

`pick` never chooses on its own, not even with one finalist. It copies the chosen variant into
the post's `copy.json` among the drafts (an earlier `copy.json` goes to
`variants/replaced/`), never over an approved or published post, and records in `choice.json`
the text read, its `revision` (the hash of that text) and the `decision`: `by` (`--by`), `at`,
`below_threshold`, `reason`, the scores, the thresholds, the readings and the finalists of that
moment. A variant every reader read that is not a finalist (an 8 when a finalist needs more than
8) is picked only with `--below "<reason>"`, the author's explicit choice; a finalist never takes
`--below`. A new pick moves the earlier `choice.json` to `variants/choices/01.json`, `02.json`,
…, and `unpick` moves it there too, with `undone`, leaving `copy.json` as it is. A `choice.json`
written by an earlier engine (no `version`) still guards the text; one whose `revision` is not
the text it records stops `check` and `render`. From then on `check`, `fill`, `render` and `deliver` stop when the visible text of
the post is no longer the one read, with the difference; a new image, layout or caption needs no
new reading. `--prune` removes the other variants, their readings, the ranking and the zip of
that post only. Picking a text is not approving the post (`reelforge approve`) nor publishing it.

### Required assets and cited sources

A brand pack declares the files its template needs; `check`, `fill` and `render` stop before the
render, naming the slides and the file, when one is missing or empty. Fonts, colours and logos stay
the brand pack's choice: the engine only checks presence.

```toml
# brand.toml
[[assets.required]]
file = "brand/assets/logo.png"   # from the project root
blocks = ["cover"]               # optional: the block kinds of the slides that show it (all without)
```

A post lists the files each carousel slide uses (logos, icons) in `assets.json` beside its
`copy.json`, relative to the post folder:

```json
{"slides": {"2": ["logos/openai.com.png"], "3": ["logos/alter.png"]}}
```

```sh
$ reelforge check skydive
skydive: slide 3 needs logos/alter.png, which is missing in /home/me/page/content/drafts/skydive
```

`facts.json` keeps citable sources in `research` and references used only as inspiration (a video
seen, a post that gave the idea) in `inspiration`, never cited:

```json
{"research": [{"url": "https://openai.com/index/skydive/", "fact": "Skydive replaces 15 apps."}],
 "inspiration": [{"url": "https://www.youtube.com/watch?v=...", "author": "Some Creator", "title": "Ten AI apps"}]}
```

Slide credits come only from `research`. `check` stops when the caption names an inspiration (its
URL or its author), when a slide takes one as its `source`, or when a URL is in both lists.

### The formats of one post

A post inherits `page.formats`. To make one post in fewer formats (a carousel on a page that also
makes reels), name them in its `copy.json`:

```json
{"format": "explainer", "formats": ["carousel"], "name": "skydive", "...": "..."}
```

`check`, `fill`, `render` and `handoff` all read the same rule: without the field, the page
formats; with it, its list, which must be non-empty, without repeats and among `reel`, `carousel`
and `image` (otherwise they stop with the reason). `render <post> reel` still renders one piece on
request, but readiness follows the formats of the post. `handoff` reports them as `formats`, and
the carousel is ready only with every slide `post-1.jpg` … `post-N.jpg` of the post, non-empty and
without extra files of an older render; `problems` names each missing, empty or extra slide:

```sh
$ reelforge handoff skydive
post: skydive
...
formats: carousel
ready: no (missing carousel)
carousel: slide 5 is missing (/home/me/page/out/skydive/post-5.jpg)
carousel: post-10.jpg is not one of the 9 slides of the post: render the carousel again
```

The state (the folder: drafts, approved, published) and readiness (the files in `<renders>`) stay
separate: a published post stays published when its local files are gone.

### The series of one post

A post may belong to one of the page's recurring series, whatever its model or formats (a reel
and a carousel can share a series, two series can share a model). Name it in `copy.json`:

```json
{"format": "explainer", "formats": ["carousel"], "series": "Toolbox", "...": "..."}
```

The project owns the names and what they mean; the field is optional and, when there, a nonblank
string (`check` and `handoff` stop otherwise, and a text variant with a wrong one is not read).
`variants pick` keeps the draft's series: a variant without one gets the draft's, a variant with
another one too (the command says which it kept), an untagged draft adopts the variant's, and a
draft with a wrong one stops the pick until it is fixed. The blind reader never sees it, so
changing the series alone needs no new reading. The Handoff, live and in `handoff.json`, carries
it as `series` beside `model`, only when the post has one; `reelforge handoff <post>` prints it
as a `series:` line.

`reelforge render <post> image` writes one 1080×1350 JPEG, `<renders>/<post>/image.jpg`, without
carousel navigation or changes to the existing reel, slides, or caption. In contrast, the
top-level `reelforge image` command generates an asset with the Image Provider.

The render with HyperFrames needs `npx`, `ffmpeg` and `ffprobe`. It runs the HyperFrames version
that the scripts of the format's `package.json` pin (`hyperframes@<version>`), never the latest,
and stops if the pin is missing. The reel goes to the social level (-15 LUFS, peak at most
-1 dBTP) and the render stops if it stays off; a silent reel (no music in the brand pack and no
voiceover, only project sound effects) is not brought to a level, only its peak is checked.
A reel with no audio stream skips audio checks, but still gets the motion check.

### Optional project audio

No effect or music is supplied by the Engine. To opt in, supply your own files in the Brand pack:

```toml
[style]
# Merge these keys into your existing [style] table.
sfx = "brand/effects"
music = "brand/music" # optional directory of MP3 tracks long enough for the reel

[style.sfx_roles]
sticker = "my-chime.wav"
name = "my-impact.wav"
pose = "my-chime.wav"
cut = "my-transition.wav"
```

Role filenames are relative to `style.sfx`; choose any filenames. Omit any role to skip its
sound. An explicitly mapped missing file or invalid mapping stops with its configuration key.
The Engine never downloads or generates replacement audio. Music selection keeps a deterministic
rotation among project MP3 tracks long enough for the reel; without one, there is no music clip.
Refilling removes unchanged engine-staged effects when no longer configured; previously staged
music and Voiceover are also removed when no longer supplied. Effects ownership is recorded in `assets/.reelforge-sfx.json`; destination-only clips, user
replacements, symlinks and files staged before this manifest existed are never removed or
replaced. Remove obsolete pre-manifest copies manually if no longer needed.

Migrating an existing `style.sfx` directory: add explicit `[style.sfx_roles]` entries for the
built-in effects you want. No legacy filenames are inferred. A configured directory without
that table warns that built-in effects are omitted; an explicitly empty table opts out quietly.
A music library with files but no track long enough warns and produces no placeholder.
Custom blocks' existing `Sound(src=...)` sources remain literal project paths, not role names.
They can opt into a project effect with `Sound(..., src="", role="sticker")`; roles are resolved
before the provider-neutral Scene Plan reaches the Renderer.

To fill and render without internet access, first cache the pinned HyperFrames package and its
browser. Set `REELFORGE_GSAP_PATH` to the absolute path of a trusted local GSAP 3.14.2
`gsap.min.js` **before** running `reelforge fill`. HyperFrames loads the copy staged with the
generated pages instead of requesting it from the CDN. Its local render server still needs
loopback access. An unset variable keeps the normal CDN behavior.

A post with a voiceover (`voice.wav` and `timings.json` in `voices/` of its folder, written by the
`voice` skill; `[files]` of `speech_voice` may rename them) gets a reel aligned on it: one block of
the script per scene, in order, each scene lasting from the start of its block to the start of the
next, the last voiced one until the voiceover ends; the scenes after it (for example the closing)
keep the length of their block. The voiceover plays on its own track at full volume, the music
lower under it. Only commands preparing a reel look for Voiceover or select project music.
When preparing a reel, `fill` and `render` stop before writing anything if only one of the two
files is there, if one of them cannot be read (a `voice.wav` that is not a WAV, a `timings.json`
without the `start` of each block, or starts that would give a scene of no length) or if the
script has more blocks than the reel scenes. Without the two files the reel is the same as before.

Lip sync of the presenter is a separate step after the final audio: `reelforge presenter-track
<post>` (extra `outfit`: numpy) analyses `voice.wav` once and writes the **presenter track**
`voices/presenter-track.json` next to it: one viseme per frame (15 per second: `rest` in silence,
`closed` on short dips, `fv` on fricatives, `small` when quiet, `round` / `open` / `wide` when
louder, from the loudness and brightness of the voice, so any language works) and the envelope of
the talking bob, plus the **blinks** (`"blink": {"duration": 0.11, "times": […]}`): the first
between 1.5 and 2.5 s, then one every 2.7 to 4.9 s, all drawn from a seed taken from the
post's name, moved off the 0.3 s around each scene start and each pose change. The same `voice.wav` and post give the same
track. `fill` and `render` only read it (no extra dependency): in each voiced reel scene whose
presenter is in a **talking pose** of the post's outfit, the mouth patches follow the visemes over
the pose and she bobs with the voice in place of the periodic hop; at each blink of the track that
falls in the scene she blinks with the eyelids (`reelforge eyelids`) of the pose she is in then, and
a pose without eyelids does not blink. Redo the step whenever the audio or its timings are redone: a track older
than `voice.wav` or `timings.json` stops `fill` and `render` with one line:

```text
my-post: /home/me/content/my-post/voices/presenter-track.json is older than voice.wav: run `reelforge presenter-track my-post` again
```

The same step writes the **pose changes** (`"poses": [[time, pose], …]` in the track): inside each
voiced scene whose presenter is in a talking pose, she switches to another talking pose of the
post's outfit every 2 to 4 seconds, about 0.1 s before the start of a word, with a small pop; across a stretch without words, at even
steps of at most 4 seconds. The
words come from the optional **word timings** of `timings.json`, a `words` list in each block
(`[{"word": "light", "start": 3.6, "end": 3.9}, …]`, in seconds of `voice.wav`), which the `voice`
skill writes when the Transcription Provider times words (`openai-compatible` with `verbose_json`
and word timestamps; `words = false` in `[check]` of the voice settings turns that call off);
without them the changes are evenly spaced, about every 3 seconds. A file
without `words` keeps working as before. The cover and closing poses (`greet`, `celebrate`) are
never changed nor switched to, and the same post and timings give the same changes. `fill` and
`render` dress every talking pose she switches to; a track without `poses` (or with none) keeps
her in the pose of the slide.

The fallback rule: a brand pack without a presenter, a presenter without talking poses, a post
without a Voiceover and a voiced post without a track all render exactly as before, with a still
pose. Only the reel moves; carousels and images never read the track.

### Public Python imports

Use `reelforge.api` for project code and brand packs, and `reelforge.cli_extension` for
project-owned command wrappers. Neither import reads project configuration. Other package
modules are internal.

| `reelforge.api` | Supported names |
| --- | --- |
| Configuration and paths | `project`, `ConfigError`, `language`, `knowledge`, `post_folder`, `post_folders`, `slug` |
| Posts and captions | `composed`, `first_scene`, `cover_ms`, `EXPLAINER`, `MAX_SLIDES` |
| States and content repository | `approve`, `mark_published`, `StateError`, `commit_and_push`, `GIT` |
| Renderer | `base`, `check_render`, `render_reel` |
| Brand pack | `brand_pack`, `brand_texts`, `BrandTexts` |
| Brand pack blocks, models, and text rules | `Block`, `Check`, `Fill`, `Sound`, `variable`, `standard_fill`, `CATALOG`, `Model`, `caption_problems`, `slide_themes`, `by_source`, `hook_text`, `hook_size`, `reading_scene` |

#### Extend the command line

`reelforge.cli_extension` exports `ready`, `options`, `run`, and `checked`. For example:

```python
import sys

from reelforge.cli_extension import checked, options, ready, run

argv = sys.argv[1:]
if argv in (["--help"], ["-h"]):
    print("Usage: project <Engine command | folders | validate POST>")
    sys.exit(0)

ready()
args, content, renders = options(argv)
if not run(args, content, renders):
    match args:
        case ["folders"]:
            print(content)
            print(renders)
        case ["validate", post]:
            print(checked(post, content))
        case _:
            sys.exit("Unknown project command")
```

Handle commands that need no project, such as wrapper help, before calling `ready()`. It loads
the project's configuration and brand pack and exits with an error if they are invalid.
`options(argv)` starts with the configured folders, uses the examples folder for both when
`--example` is present, then applies `--content=<dir>` and `--out=<dir>` overrides. The last
override for each folder wins. Other arguments are left for the Engine or the wrapper.

`run(args, content, renders)` handles recognized Engine command invocations and returns
`False` for unrecognized invocations. It is not the installed CLI entry point: wrapper help and
other wrapper-specific routing are yours to handle. For a project-specific command,
`checked(post, content)` returns the same success line as `reelforge check` and uses the same
Engine rules and project `[checks]`. Failures exit with status 1; checks that cannot run exit with
status 3 unless a check also failed.

#### Migrate CLI imports in 0.3.x

Starting in **0.3.x**, import `ready`, `options`, `run`, and `checked` from
`reelforge.cli_extension` instead of `reelforge.api`. The old import paths are removed in the
same release that introduces the extension, with no compatibility period. The helpers and
their behavior are unchanged.

Separately, `reelforge.api.check_hyperframes` became `reelforge.api.check_render`; the old
name was removed in 0.4.0.

#### Migrate brand pack blocks in 0.4.x

Starting in **0.4.0**, the Renderer stages the fonts and the presenter image itself. Three old
names still work until 0.5.0 and raise a `DeprecationWarning` that names the replacement:
`Brand.font_faces` and `Font.face` (the Renderer writes the font faces) and
`reelforge.presenter.IMAGE` (now `reelforge.blocks.PRESENTER_IMAGE`).

A Renderer adapter now also answers `audio(project)` with the reel's audio facts, and the
Scene Plans carry absolute `sources` that the Renderer copies into its own project. The
`handoff.json` `cover_ms` and `first_scene_seconds` of a voiced reel now follow the first voiced
scene, as rendered.

### Publishing boundary and Handoff

Publishing infrastructure — queue, object storage, posting calendar, review studio, publishing
workers and Instagram Graph API calls — stays outside the Engine in an external publishing
application ([ADR 0002](docs/adr/0002-publishing-stays-outside-the-engine.md)). Every
`reelforge render <post>` (full render or single piece `reel`, `carousel`, `image` or `caption`) writes
`handoff.json` (`handoff_version: 1`) in `<renders>/<post>/` (or `<examples>/<post>/` with
`--example`) while preserving metadata for sibling pieces already rendered in that folder:

```json
{
  "handoff_version": 1,
  "post": "post-01",
  "name": "Compound interest",
  "model": "explainer",
  "series": "Toolbox",
  "language": "en",
  "caption": "Stripped caption text",
  "caption_file": "/abs/path/out/post-01/caption.txt",
  "reel": {
    "file": "/abs/path/out/post-01/reel.mp4",
    "cover_ms": 2700,
    "first_scene_seconds": 3.0
  },
  "carousel": {
    "files": [
      "/abs/path/out/post-01/post-1.jpg",
      "/abs/path/out/post-01/post-2.jpg"
    ]
  },
  "image": {
    "file": "/abs/path/out/post-01/image.jpg"
  },
  "creative": {
    "hook": "Composed hook text",
    "outfit": "base",
    "slides": ["cover", "point", "closing"]
  }
}
```

All media and caption paths are resolved absolute paths, and carousel files are ordered numerically
(`post-2.jpg` before `post-10.jpg`); an animated slide is its `post-N.mp4`, in its place among the
JPEG slides. The `image` field is additive in version 1: an object with
the absolute `file` path when `image.jpg` exists, otherwise `null`. Unrendered `reel`, `carousel`
and `caption_file` are also `null`, as is `creative.outfit` when there is no presenter. `series`,
also additive, is the editorial series of `copy.json` and is left out when the post has none. `handoff.json`
intentionally omits mutable folder state (`drafts`/`approved`/`published`) so `approve` and
`mark-published` never leave a stale state on disk; `handoff_version` changes only on breaking
field changes or removals, and new optional fields may be added.

To inspect live state and render readiness without relying on a cached file, run
`reelforge handoff <post> [--json]` (honouring `--example`, `--content=` and `--out=`). It
composes the post and resolves the live Handoff payload plus canonical `state` (`"drafts"`,
`"approved"`, `"published"`, or `null` in stateless folders), `ready` and `missing`. Readiness
requires `caption.txt` and the file or files for each format in `page.formats`: `reel.mp4` for
`reel`, at least one `post-N.jpg` for `carousel`, and `image.jpg` for `image`. A carousel cannot
satisfy the image requirement. Without `--json`, the single-post summary shows `image: <file>`
when present.

The structure a publishing application reads (content states, the `formats` field of
`copy.json`, `publication.json`) is a versioned contract in [`contract/`](contract/README.md):
schemas, cases and an example content folder, checked against the Engine by
`tests/test_contract.py`. Pin a ReelForge tag to read it; `handoff.json` and `delivery.json` are
never a date source.

State transitions via `approve` and `mark-published` show up immediately without re-rendering.
`reelforge handoff --approved [--json]` applies the same readiness checks to every post under
`states.approved`, sorted by folder name. It returns `[]` with `--json`, or `"no approved posts"`
without it, when none exist.

## Claude Code plugin

The repository is also a Claude Code plugin, `instagram-reel-forge`, and its own marketplace. The
plugin and the package share one version (`.claude-plugin/plugin.json` and `pyproject.toml`) and
are released together with one `v*` tag.

| Path | What it holds |
| --- | --- |
| `.claude-plugin/plugin.json` | the plugin manifest |
| `.claude-plugin/marketplace.json` | the marketplace, with this repository as its only plugin |
| `hooks/hooks.json`, `hooks/check-post.sh` | the check hook |
| `skills/`, `agents/` | the plugin's skills and agents |

This route is optional and requires a working Claude Code installation/account. Complete the
CLI installation in the [Quickstart](#quickstart-render-the-bundled-example) first; the plugin
does not install Python or the engine. In the same shell, using the same `REELFORGE_REF`:

```sh
reelforge --help
claude plugin marketplace add "SpatariuRares/instagram-reel-forge#${REELFORGE_REF}"
claude plugin install instagram-reel-forge@instagram-reel-forge
```

`claude --plugin-dir <checkout>` loads the plugin from a local checkout instead, for development.

The skills: `init` (a new project), `init-presenter` (the presenter step by step: her
character, the base outfit sheet and its poses (or an existing Talking Explainer mascot imported
with `reelforge import-mascot`), then her expressions, talking poses and voice,
with `scripts/presenter_status.py` to say which steps are done, missing or broken and resume at
the first missing one, and `scripts/hear_voice.py` to hear her voice before it is declared
in `[knowledge]`), `prepare-post` (one post from facts to an approved render,
with the `post-writer` agent and the critiques `copywriter`, `substance`, `find-meme`, `director`
and `reel-critic`, and, with `[reader_test]`, the reader test of the texts with one fresh
`ideal-reader` agent per variant and profile), `reader-profile` (an ideal follower of the page for
the reader test, asked to the owner and declared in `[reader_test]`), `three-model` (a
Three.js model of the brand pack, new or already made, registered in its catalog and checked
with `reelforge three preview`), `images`, `voice`, `viral` (the swipe file), `montage` (a reel cut from the author's own footage),
`plan-posts` (a batch of posts at once: candidates to pick from, then one Batch plan in
`<renders>/plans/` with the posts chosen, the shared resources and the candidates discarded) and
`to-briefs` (one Post brief per post of a Batch plan, or of a batch agreed in the conversation, and
one per shared resource, with `scripts/frontier.py` to list which briefs of the renders folder, or
of one Batch plan, are ready, blocked or done, and `scripts/brief_status.py` to set a brief's
status).

The plugin calls the `reelforge` on PATH. After a Write or Edit of a post's `copy.json` or
`facts.json`, the hook finds the project's `reelforge.toml` walking up from the edited file (or,
for content kept in another repository, from the session folder) and runs `reelforge check
<post>` only when the file is in a post folder of `folders.content` or `folders.examples`
(`<folder>/<post>/` or `<folder>/<state>/<post>/`, with the state names of `[states]`; examples
get `--example`). `reelforge check` also runs any commands declared in `[checks]` of
`reelforge.toml`. Broken rules and failing project checks go back to the writer, agents included
(exit 2, on stderr); checks that cannot start or finish are reported on stderr without blocking
(exit 0); anything else is silent. Without `reelforge` on PATH the hook says how to install it.
The logic is `reelforge hook-check` (`src/reelforge/hook.py`), which reads the hook payload on stdin.

## For skills

The skills and agents of the plugin hold only the method; what belongs to a project (its
lessons, its hooks, its niche, the voice of its presenter) lives in project files. A skill never
hardcodes a path: it runs `reelforge info --json` from the project and reads the folders, the
post types and the knowledge files there. If the command fails (no `reelforge.toml`, a broken
brand pack) the skill stops and shows its one line.

```json
{
  "info_version": 1,
  "engine": "0.2.0",
  "root": "/home/me/my-page",
  "config": "/home/me/my-page/reelforge.toml",
  "folders": {"content": "/home/me/my-page/content", "renders": "/home/me/my-page/out",
              "examples": "/home/me/my-page/examples", "brand": "/home/me/my-page/brand",
              "reference": null},
  "states": {"drafts": {"name": "drafts", "path": "/home/me/my-page/content/drafts"},
             "approved": {"name": "approved", "path": "/home/me/my-page/content/approved"},
             "published": {"name": "published", "path": "/home/me/my-page/content/published"}},
  "page": {"type": "educational", "language": "en", "formats": ["reel", "carousel", "image"],
           "preset": {"description": "One subject explained per post: …",
                      "model": "explainer", "post_type": "explainer",
                      "formats": ["reel", "carousel"],
                      "critiques": ["copywriter", "substance", "find-meme", "director",
                                    "reel-critic"],
                      "copy_rules": ["The hook asks a question or sets a contrast, …", "…"],
                      "metric": "saves"}},
  "post_types": {"explainer": {"model": "explainer", "facts_command": null}},
  "providers": {"speech": "elevenlabs", "transcription": "openai-compatible",
                "images": "codex", "renderer": "hyperframes"},
  "image_providers": ["codex"],
  "provider_settings": {},
  "brand": {"name": "Plain Money", "file": "/home/me/my-page/brand/brand.toml",
            "voice": "/home/me/my-page/brand/voice.md", "presenter": false},
  "knowledge": {"voice": {"path": "/home/me/my-page/brand/voice.md", "exists": true},
                "niche": {"path": "/home/me/my-page/brand/knowledge/niche.md", "exists": true}}
}
```

All paths are absolute. `info_version` changes only when a field changes meaning or goes away;
new fields may appear. `reelforge info` without `--json` prints the same for people.

The knowledge files are the `[knowledge]` table of `brand.toml`: a key, a file (or folder)
relative to the project root, like the other brand pack paths. All keys are optional, and a
skill may document keys of its own (lowercase letters, digits and `_`). The known ones, with the
skills and agents of the plugin that read them (*writes*: the skill also writes the file):

| Key | What the skills expect | Read by |
| --- | --- | --- |
| `voice` | voice and tone of the page; without, the `texts.voice` file of `[texts]` | `prepare-post`, `post-writer`, `copywriter`, `substance`, `find-meme`, `voice`, `viral` |
| `lessons` | what worked and what did not, from the numbers of the published posts | `prepare-post`, `plan-posts`, `post-writer`, `copywriter`, `director`, `find-meme`, `viral` (*writes*) |
| `swipe` | the hooks that work now in the niche, to try | `prepare-post`, `plan-posts`, `post-writer`, `viral` (*writes*) |
| `niche` | the niche: who the page talks to, the field and its roles | `prepare-post`, `plan-posts`, `post-writer`, `copywriter`, `substance`, `find-meme`, `viral` |
| `hook_examples` | examples of good and bad hooks of the page | `prepare-post`, `plan-posts`, `post-writer`, `copywriter` |
| `image_library` | the folder of the approved images, reusable across posts | `prepare-post`, `images` (*writes*), `find-meme` |
| `presenter_character` | who the presenter is: look, character, how she speaks | `prepare-post` (*writes* new traits), `post-writer`, `copywriter`, `substance`, `images`, `find-meme`, `voice`, `init-presenter` (*writes*) |
| `prepare_post` | the project's rules for the post flow: sources, model fields, next steps | `prepare-post`, `plan-posts`, `post-writer` |
| `copy_rules` | the project's rules on texts: what a post never says, what a type must hold | `prepare-post`, `plan-posts`, `post-writer`, `copywriter`, `substance` |
| `calendar` | the publishing order of the posts, to find the neighbours of a post | `copywriter`, `substance`, `find-meme` |
| `images` | the project's rules for images: where they may appear, how they are saved | `images`, `find-meme` |
| `meme_library` | the folder of the approved memes; without, `image_library` | `prepare-post`, `images` (*writes*), `find-meme` |
| `presenter_guide` | the presenter's outfits, poses and expressions, and when to use each | `images` (*writes*), `find-meme`, `init-presenter` (*writes*) |
| `presenter_prompts` | prompts of the presenter's outfit, expression, mouth and eyelid sheets | `images`, `init-presenter` (*writes*) |
| `reel_taste` | the page's decisions on how its reels look: presenter, camera, cuts | `reel-critic`, `director` |
| `reel_calibration` | reference reels already judged, with why they pass or must be redone | `reel-critic` |
| `direction_decisions` | the direction proposals the user accepted or rejected, and why | `director`, `prepare-post` (*writes*) |
| `accounts` | the accounts watched for the swipe file, with the date of the last study | `viral` |
| `speech_voice` | the presenter's voice settings, TOML, with one section per Speech Provider (`[elevenlabs]`, `[openai-compatible]`); only the section of `providers.speech` is required; the optional check of the takes by the Transcription Provider (`providers.transcription`) reads `[check.<provider>]` (`[check.openai-compatible]`: `url`, `model`, `key_env`) and is skipped without its `url`; `script_guide` in a section names the brand pack's own Script Guide, which replaces the one shipped in `skills/voice/guides/` (`skills/voice/speech-voice.toml`) | `voice`, `init-presenter` (*writes*) |
| `speech_notes` | notes on the spoken voice: respellings, names kept on screen | `voice` (*writes*) |
| `speech_bench` | the test sentences for a new speech model, one per line with a code | `voice` |

`reelforge init` writes them all, commented out, in the `[knowledge]` table of the skeleton.

The work of a post lives outside the content folder, in `<renders>/<post>/` (in
`<examples>/<post>/` for a trial post): the design in `plan.md` (`prepare-post` writes it,
`director plan` reads it), the verdicts in `critique/` (`copy.md` of `copywriter`, `substance.md`
of `substance`, `critique.md` and the frames of `reel-critic`), the proposals of `director` in
`direction/direction.md`. Images are born as drafts in `bozze/` of the presenter folder (of the
brand pack without a presenter), one folder per kind; the blank meme templates of `find-meme` go
in `bozze/references/`, where the `images` skill reads them.

A declared file that does not exist is `"exists": false` in the JSON and one line on stderr
(`knowledge.lessons: … does not exist`); the command still succeeds, because a skill may be the
one that writes it (`lessons` is written by the page's analytics, outside the engine). A skill that needs a file says which key
to declare, or skips that calibration, as its own instructions say. In Python, a project reads the
same through `reelforge.api.knowledge()`.

## Development

```sh
uv sync
uv run python -m unittest discover -s tests -t .
uv run ruff check . && uv run ruff format --check .
claude plugin validate .   # the plugin manifest and the marketplace, when claude is installed
```

The tests use no network and no HyperFrames, except `tests/test_e2e.py`: the whole path of the
example post with nothing mocked, from an empty folder to `reel.mp4`, the slides and the caption.
It runs the real HyperFrames (npx downloads the pinned version the first time) and ffmpeg, so it
is skipped where `npx`, `ffmpeg` or `ffprobe` are missing, like the CI; alone,
`uv run python -m unittest tests.test_e2e`. With the tools and browser already cached, run that
module with `REELFORGE_GSAP_PATH` set to exercise the real render offline. The other tests run on
the test project of this repo
(`reelforge.toml` at the root, in Italian, with the brand pack of `tests/fixture/brand/`);
`tests/test_language.py` composes the same examples in English. The reference test compares the
example projects with the copy in `tests/riferimento/hyperframes/`, the folder of the Renderer
that made them: after an intended change of the assembly,
`uv run reelforge reference` rewrites it, to reread in the diff.

`tests/test_english.py` keeps the engine in English: it fails if a comment or docstring of `src/`
(Python modules, and the comments of the HTML, CSS and JS parts) has a line with two or more
frequent Italian function words («il», «della», «che», «è», …), once quoted names («…», `…`) are
removed. Strings in the code (the fixed texts of `language.py`, the sample texts of the fragments)
are content and are not read.

Branches and releases: work from `develop`, `main` only for releases, each with an annotated `v*`
tag. Commits follow Conventional Commits, in English. The CI (`.github/workflows/ci.yml`) runs on
pull requests and by hand.

## License

ReelForge-owned code and documentation are available under the [MIT License](LICENSE).
Bundled third-party assets retain their own terms: the example fonts use the
[SIL Open Font License](examples/brand/fonts/OFL-inter.txt)
([Space Grotesk notice](examples/brand/fonts/OFL-space-grotesk.txt)). No audio files are bundled.

Third-party code: the mouth fit (`src/reelforge/mouths.py`), the eyelid fit
(`src/reelforge/eyelids.py`), the mascot import (`src/reelforge/import_mascot.py`), the presenter track (`src/reelforge/visemes.py`), its blinks
(`src/reelforge/blinks.py`) and its pose changes (`src/reelforge/pose_track.py`,
`formats/reel/hyperframes/poses.js`) derive their algorithms from `mouth-fit.py`, `blink-fit.py`,
`build-presenter.py` and `presenter-track.json` / `set-presenter.py` of [Talking Explainer](https://github.com/brewed-ops/talking-explainer),
MIT License, Copyright (c) 2026 Kenneth Villar ([license text](docs/licenses/talking-explainer.txt)).
The modules derived from it carry this attribution in their header.
