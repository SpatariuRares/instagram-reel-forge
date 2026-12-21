---
name: init
description: Set up a new reelforge project (Instagram page, instagram-reel-forge engine) by asking the owner one question at a time, then running `reelforge init`. Use to start a new page or project, to ask how to configure it, or when reelforge.toml is missing. Changes nothing on a configured project.
---

# Init

`reelforge init` writes `reelforge.toml` and a brand pack skeleton from answers; it asks nothing.
This skill asks the questions and calls it. It never writes or edits the configuration by hand and
never overwrites anything.

## 1. Is the project already configured?

Run `reelforge init` with no arguments in the folder the user wants as the project root.

- "already exists: init changes no file": show the configuration it prints and stop. To change it
  the user edits `reelforge.toml` / `brand.toml` by hand (or removes them to start over); say so,
  do not do it for them.
- "language is the content language…": nothing is configured, go on.
- `reelforge` not on PATH: tell the user to install it at the plugin's version
  (`uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v<version>`) and stop.

## 2. Ask the questions

Ask **one question at a time**, in the user's language, and wait for each answer. Offer the
default in brackets; an empty answer takes it. Files the user names must exist (check, ask again).
Defaults for formats and post types come from the Page Type Preset; `reelforge init --help`
lists the page types with their descriptions and every option.

1. **Content language**: `en` or `it`.
2. **Page type** [educational], from `--page-type` in the help.
3. **Formats** among `reel`, `carousel`, `image` [the preset's].
4. **Brand pack**: their own, or the example one (`examples/brand/` at the plugin root: no
   presenter, its own fonts and colours, only the name changes). With the example, skip 6-9 and 11.
5. **Name** of the page.
6. **Mark**: an SVG logo with its viewBox, optional [none: only the name shows].
7. **Tokens and fonts**: a CSS tokens file or three hex colours (background, text, accent); display
   and body fonts, each a family and a woff2 file [placeholders].
8. **Presenter** [no]. She is made later with the `init-presenter` skill either way.
9. **Hashtags** of every caption [one from the name].
10. **Post types and their facts source**: each type, its model, and the command that prints its
    facts as JSON, or none [the preset's type and model, no source]. To try without a backend,
    offer `python3 <plugin root>/examples/facts/from_file.py <file.json>` (format in
    `examples/README.md`).
11. **Voice**: a few sentences on voice, tone and audience.
12. **Speech Provider**: `elevenlabs` or `openai-compatible` [elevenlabs].
13. **Image Provider**: `codex` (ChatGPT subscription), `agy` (Antigravity CLI, Google AI
    subscription) or `openai-compatible` [codex]. One now; more can be listed later in
    `providers.images`. For `openai-compatible` also ask `url` (without `/v1`), `model`, `key_env`
    (the variable's name, never the key) and optional `size`.

Do not ask the other providers: Transcription is `openai-compatible`, the Renderer `hyperframes`.

## 3. Run init

Summarize the answers and get a confirmation. Write them as JSON **outside the project** (e.g.
`$TMPDIR`) with the keys of `reelforge init` (listed in the docstring of `src/reelforge/init.py`):

```json
{
  "language": "en",
  "page_type": "educational",
  "formats": ["reel", "carousel"],
  "name": "Plain Money",
  "colors": {"background": "#f4f6f1", "text": "#14231b", "accent": "#2f9e5b"},
  "fonts": {"display": {"family": "Space Grotesk", "file": "fonts/display.woff2", "weight": "300 700"}},
  "presenter": false,
  "hashtags": ["#plainmoney"],
  "post_types": {"explainer": {"model": "explainer", "facts_command": "python3 facts.py"}},
  "voice": "Short sentences, second person.",
  "providers": {"speech": "elevenlabs", "images": "openai-compatible"},
  "images_settings": {"url": "http://localhost:8080", "model": "gpt-image-1", "key_env": "IMAGES_API_KEY"}
}
```

`images_settings` only with `"images": "openai-compatible"`. With the example brand pack, keep only
`language`, `page_type`, `formats`, `name`, `post_types`, `providers` (and `images_settings`) plus
`"brand_from": "<plugin root>/examples/brand"`.

Run `reelforge init --answers <file>` from the project root, then delete the file. If it stops,
init wrote nothing: ask the wrong answer again and rerun.

## 4. Show what is left

Relay init's `to do:` lines and run `reelforge info` to show the resolved project.

The `[knowledge]` table of the new `brand.toml` lists, commented out, the optional knowledge keys
the skills read: `voice`, `lessons`, `swipe`, `niche`, `hook_examples`, `image_library`,
`presenter_character`, `prepare_post`, `copy_rules`, `calendar`, `images`, `meme_library`,
`presenter_guide`, `presenter_prompts`, `reel_taste`, `reel_calibration`, `direction_decisions`,
`accounts`, `speech_voice`, `speech_notes`, `speech_bench` (the README's "For skills" says who reads
each). None is required; the user uncomments a line once the file exists.

The skeleton names no Python modules, so init writes no `python_path`. A brand pack that names
modules of its own (`[cover] art`, `[texts] rules` in `brand.toml`) needs their folders, relative
to the root, at the top of `reelforge.toml`: `python_path = ["social"]` for
`social/auxio/cover.py` (module `auxio.cover`). An import failure names the module, the folders
searched and the error.

Next: the first post with the `prepare-post` skill, or by hand `reelforge facts <type> <id>`, its
`copy.json`, then `reelforge fill <id>`.
