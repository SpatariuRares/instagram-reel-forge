---
name: init
description: Set up a new reelforge project (an Instagram page made with the instagram-reel-forge engine) by asking its owner the questions one at a time, then running `reelforge init` with the answers. Use when someone wants to start a new page or project with reelforge, asks how to configure it, or a reelforge command says reelforge.toml is missing. On a project that is already configured it shows the configuration and changes nothing.
---

# Init

`reelforge init` writes `reelforge.toml` and a brand pack skeleton from answers; it asks
nothing. This skill asks the questions and calls it. It never writes or edits the configuration
by hand and never overwrites anything.

## 1. Is the project already configured?

Run `reelforge init` with no arguments in the folder the user wants as the project root.

- It prints "already exists: init changes no file" and the configuration: show it to the user,
  in their language, and stop. To change it, they edit `reelforge.toml` and `brand.toml` by hand
  (or remove them to start over): say so, do not do it for them.
- It stops with "language is the content language…": nothing is configured, go on.
- `reelforge` is not on PATH: tell the user to install it at the plugin's version
  (`uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v<version>`) and stop.

## 2. Ask the questions

Ask **one question at a time**, in the user's language, and wait for the answer before the next.
Offer the default in brackets; an empty answer takes it. Keep each answer as given.

1. **Content language** of the posts: `en` or `it` (the only ones the engine knows).
2. **Page type**: run `reelforge init --help` and offer the page types listed under
   `--page-type`, each with its one-line description [educational]: `educational` (one subject
   explained per post), `meme` (one joke per post, a setup and its punchline on one image),
   `news-recap` (the week's news in one short recap whose length follows the news, 3 to 5
   sourced items) or `promotional` (one offer per post, with a proof and a call to action).
   Its Page Type Preset fills the defaults of the next questions.
3. **Formats** usually produced, among `reel`, `carousel`, `image` [the formats of the page
   type's preset: `reel`, `carousel` for `educational`, `news-recap` and `promotional`; `image`, `reel` for
   `meme`].
4. **Brand pack**: build their own, or start from the example brand pack that ships with this
   plugin (`examples/brand/` at the plugin root, two folders above this skill)? The example has no
   presenter, its own fonts and colours; only the name can change. With the example, skip
   questions 6 to 9 and 11.
5. **Name** of the page, the one in the brand slot of every block.
6. **Mark**: the path of their logo, an SVG with its viewBox. Optional: a page without a logo
   (a faceless page whose identity is its presenter) shows only its name [none].
7. **Tokens and fonts**: a CSS file of tokens, or three colours as hex (background, text,
   accent); then the two fonts, display (titles) and body, each a family name and a woff2 file
   [placeholders to add later].
8. **Presenter**: will the posts have a presenter character? [no]. Either way she is made later,
   step by step, with the `init-presenter` skill (the to-do list names it).
9. **Hashtags**: the fixed hashtags of every caption [one from the name].
10. **Post types and their source of facts**: the kinds of posts (for example `explainer`), and for
    each one the command that prints its facts as JSON, or none. To try the engine without a
    backend, offer the example source that reads a local file:
    `python3 <plugin root>/examples/facts/from_file.py <file.json>` (format in
    `examples/README.md`). Default: the post type of the page type's preset, with its model
    (`explainer` with `explainer` for `educational`, `meme` with `meme` for `meme`, `promo`
    with `promo` for `promotional`, `news-recap` with `news-recap` for `news-recap`), without a source. A type without a model takes the
    preset's.
11. **Voice**: a few sentences on voice and tone, who the page talks to and how.
12. **Speech Provider**, the service that speaks the reels: `elevenlabs` or `openai-compatible`
    [elevenlabs].
13. **Image Provider**, the service that draws the illustrations: `codex` (Codex with a ChatGPT
    subscription), `agy` (the Antigravity CLI with a Google AI subscription) or
    `openai-compatible` [codex]. One only: more can be added later to `providers.images` of
    `reelforge.toml`, as a list in order of preference. With `openai-compatible`, ask its settings too: the server address without `/v1`
    (`url`), the image model (`model`), the name of the variable that holds the key (`key_env`,
    never the key itself), and the image size (`size`, optional) [the server picks].

The other kinds have one Provider each: say so, do not ask. The Transcription Provider, which
checks the takes of the voice, is `openai-compatible`; the Renderer, which makes the video and
the slides, is `hyperframes`.

Paths are relative to the project root or absolute; a file the user names must exist (check it
before going on, and ask again if it does not).

## 3. Run init

Summarize the answers and ask for a confirmation. Then write them as a JSON file **outside the
project** (for example in `$TMPDIR`), with the keys of `reelforge init` (the docstring of
`src/reelforge/init.py` of the engine lists them):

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

`providers` holds the answered kinds; init writes every kind, the default for the others.
`images_settings` only with `"images": "openai-compatible"`, each value a non-empty string.

With the example brand pack, the file has only `language`, `page_type`, `formats`, `name`,
`post_types`, `providers` (and `images_settings`) and
`"brand_from": "<plugin root>/examples/brand"`.

Run `reelforge init --answers <file>` from the project root, then delete the answers file. If it
stops with a reason, tell the user which answer is wrong, ask that question again and rerun:
init wrote nothing.

## 4. Show what is left

Relay the `to do:` lines of init (fonts, presenter poses, voice, the section of the voice
file for the chosen Speech Provider) and run
`reelforge info` to show the resolved project.

The `[knowledge]` table of the new `brand.toml` lists, commented out, the optional knowledge keys
the skills of the plugin read: `voice`, `lessons`, `swipe`, `niche`, `hook_examples`,
`image_library`, `presenter_character`, `prepare_post`, `copy_rules`, `calendar`, `images`,
`meme_library`, `presenter_guide`, `presenter_prompts`, `reel_taste`, `reel_calibration`,
`direction_decisions`, `accounts`, `speech_voice`, `speech_notes`, `speech_bench` (the engine
README, "For skills", says which skill reads each). None is required: a skill without its file
says so and goes on; the user uncomments a line once they write that file.

The brand pack skeleton names no Python modules, so init writes no `python_path`. A project needs
it when its brand pack names modules of its own: `[cover] art` (a module with `art()`) or
`[texts] rules` in `brand.toml`. The engine imports them, and with a plain `uv tool install` it
does not find them: the user adds their folders, relative to the project root, at the top of
`reelforge.toml`, for example `python_path = ["social"]` for `social/auxio/cover.py`, the module
`auxio.cover`. If a module still cannot be imported, the command names it, the folders searched
and the original error.

The next step is the first post, with the `prepare-post` skill, or by hand:
`reelforge facts <type> <id>`, then its `copy.json`, then `reelforge fill <id>`.
