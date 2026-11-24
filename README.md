# instagram-reel-forge

Reels first, also carousels and single-image posts.

The Instagram content engine: from `copy.json` (the texts) and `facts.json` (the facts, with their
sources) to the [HyperFrames](https://www.npmjs.com/package/hyperframes) projects of a reel and a
carousel, then to the reel as MP4, the slides as JPEG and the caption. The command is `reelforge`.

The engine knows nothing about the project that uses it: the brand, the extra models and the
folders come from the project and its brand pack. The engine speaks English (code, docs, command
line, messages); the posts speak the content language the project chooses. A project pins the
engine as a dependency at a tag.

## The three levels

| Level | Where | What it says |
| --- | --- | --- |
| **Engine** | this repo, the `reelforge` package | generic blocks, formats (reel and carousel), the explainer model («spiegazione»), the text rules, composition, render and checks, the fixed texts of each content language |
| **Brand pack** | a project folder, with `brand.toml` | name and logo, CSS tokens and fonts, effects and music, the presenter, the texts (hashtags, closing, phrases to avoid, voice), the project's blocks and models with their examples, the cover art, the extra fields of the facts |
| **Configuration** | `reelforge.toml`, at the project root | where content, renders, examples, brand pack and reference live; the names of the state folders; page type, content language and formats; the post types, each with its model and its source of facts |

`reelforge` finds `reelforge.toml` by walking up from the current folder; paths are relative to
that file. If the file or a field is missing, the command stops with one line and writes nothing.

### The configuration

```toml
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
type = "educational"
language = "en"                 # required: the content language of the posts, "en" or "it"
formats = ["reel", "carousel", "image"]

[post_types.explainer]          # optional: the post types
model = "spiegazione"
# facts_command = ["python3", "facts.py"]  # optional: writes the facts as JSON on stdout
```

All the fields, with the allowed values: `src/reelforge/config.py`.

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
`[facts]`. A brand pack block has the same contract as the engine ones: a folder with `BLOCK` in
`__init__.py` and its parts (`carousel.html`, `reel.html`, CSS and JS), with the brand slot
`<!-- brand -->` (the older `<!-- marchio -->` still works); a model is a Python file with
`MODEL`. All the fields: `src/reelforge/brand.py` and `src/reelforge/brand_texts.py`. A minimal
brand pack is the test one, in `tests/fixture/brand/`.

## Usage

```sh
uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v0.1.0
reelforge                     # the list of the commands
reelforge check <post>        # only the rules on copy.json and facts.json
reelforge fill <post>         # the HyperFrames projects in <renders>/<post>/
reelforge render <post>       # then reel.mp4, post-N.jpg and caption.txt
reelforge render <post> reel|carousel|caption  # only that piece
reelforge sync                # the preview of the models from their examples, <renders>/preview/
reelforge reference           # rewrites the reference of the example projects
reelforge facts <type> <id>   # facts.json from the source of the post type
reelforge approve <post>      # drafts → approved, with commit and push in the content repo
reelforge mark-published <post>  # → published, with commit and push
reelforge motion|loudness <reel.mp4>  # the motion or the loudness of a reel
reelforge illustration <name> "<subject>"  # an illustration with Codex, among the drafts
reelforge image sheets|memes|illustrations <name> <prompt.txt> [references…]
reelforge outfit <sheet> <name>       # (extra `outfit`) the cut-out poses of a sheet
reelforge expressions <sheet> <outfit> <1-4>
```

The command names of the first release still work as aliases: `riferimento` (reference),
`livello` (loudness), `illustrazione` (illustration), `immagine` (image, with the kinds `fogli`,
`meme`, `illustrazioni`), `espressioni` (expressions), the render pieces `carosello` and
`didascalia`, and the option `--esempio` (`--example`).

The render needs `npx hyperframes`, `ffmpeg` and `ffprobe`. A project that extends the command line
with its own commands imports only the public API, `reelforge.api` (`ready`, `options`, `run`, …):
the rest of the package is internal.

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

Install the command and the plugin at the same tag:

```sh
uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v0.1.0
claude plugin marketplace add SpatariuRares/instagram-reel-forge@v0.1.0
claude plugin install instagram-reel-forge@instagram-reel-forge
```

`claude --plugin-dir <checkout>` loads the plugin from a local checkout instead, for development.

The plugin calls the `reelforge` on PATH. After a Write or Edit of a post's `copy.json` or
`facts.json`, the hook finds the project's `reelforge.toml` walking up from the edited file (or,
for content kept in another repository, from the session folder) and runs `reelforge check
<post>` only when the file is in a post folder of `folders.content` or `folders.examples`
(`<folder>/<post>/` or `<folder>/<state>/<post>/`, with the state names of `[states]`; examples
get `--example`). Broken rules go back to the writer, agents included (exit 2, on stderr);
anything else is silent. Without `reelforge` on PATH the hook says how to install it. The logic is
`reelforge hook-check` (`src/reelforge/hook.py`), which reads the hook payload on stdin.

## Development

```sh
uv sync
uv run python -m unittest discover -s tests -t .
uv run ruff check . && uv run ruff format --check .
claude plugin validate .   # the plugin manifest and the marketplace, when claude is installed
```

The tests use no network and no HyperFrames. They run on the test project of this repo
(`reelforge.toml` at the root, in Italian, with the brand pack of `tests/fixture/brand/`);
`tests/test_language.py` composes the same examples in English. The reference test compares the
example projects with the copy in `tests/riferimento/`: after an intended change of the assembly,
`uv run reelforge reference` rewrites it, to reread in the diff.

`tests/test_english.py` keeps the engine in English: it fails if a comment or docstring of `src/`
(Python modules, and the comments of the HTML, CSS and JS parts) has a line with two or more
frequent Italian function words («il», «della», «che», «è», …), once quoted names («…», `…`) are
removed. Strings in the code (the fixed texts of `language.py`, the sample texts of the fragments)
are content and are not read.

Branches and releases: work from `develop`, `main` only for releases, each with an annotated `v*`
tag. Commits follow Conventional Commits, in English. The CI (`.github/workflows/ci.yml`) runs on
pull requests and by hand.
