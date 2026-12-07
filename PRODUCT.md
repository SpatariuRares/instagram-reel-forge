# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Static HTML/CSS (no build step), in a `site/` folder of this repository, publishable on GitHub Pages or Cloudflare Pages.

## Users

Two audiences, both confirmed:

- **Developers** who run an Instagram page (or build one for a client) and are comfortable with a CLI, `uv`, and Claude Code. They want a repeatable pipeline instead of hand-made posts in Canva. They install the `reelforge` CLI and the Claude Code plugin and follow the quickstart.
- **Creators and page owners** who care about the result: reels and carousels whose every claim has a source, produced at a steady pace. They may never touch the CLI themselves.

## Product Purpose

instagram-reel-forge (command `reelforge`) is the Instagram content engine: from `copy.json` (the texts) and `facts.json` (the facts, each with its source URL) it produces HyperFrames projects and renders them into a vertical reel (MP4, 1080×1920), a carousel (JPEG slides, 1080×1350) and a single image, plus the ready-to-copy caption and a publishing Handoff. The Claude Code plugin adds skills and agents that research the facts, write the texts, critique them (copywriter, substance, director, reel-critic) and stop at the owner's approval (`reelforge approve`).

Success: a visitor understands in seconds that one pair of JSON files becomes every format, with sources attached, and either installs it (developers) or wants the outcome (creators).

## Positioning

Facts first: every sentence of a post traces back to a sourced fact in `facts.json`, checked by `reelforge check` before anything renders. The critiques are separate agents with verdicts, and a human approves every post. It is an engine, not a template: the brand pack (tokens, fonts, presenter, voice, blocks) belongs to the project, and the engine knows nothing about the brand.

## Operating Context

Terminal and Claude Code. Commands: `reelforge init`, `facts`, `check`, `fill`, `render`, `handoff`, `approve`, `report`. Page Type Presets: educational, meme, promotional, news-recap, each with its model, critiques and main metric. Requires Python 3.14, uv, Node/npx, FFmpeg. Optional providers for speech (ElevenLabs or OpenAI-compatible), transcription and images (Codex, agy, OpenAI-compatible).

## Capabilities and Constraints

- Content languages: English and Italian. The engine speaks English (code, docs, CLI).
- Publishing to Instagram is outside the engine: it stops at the Handoff.
- The repository is currently **private** on GitHub; the landing's install path assumes it becomes public. Open decision: public release date and license wording on the page.
- Current release: v0.4.0.

## Brand Commitments

- Name: instagram-reel-forge; command and package: `reelforge`.
- No brand identity of its own yet. The example brand pack in `examples/brand/` is a sample, not the engine's identity.

## Evidence on Hand

- Auxio's Instagram page (@auxio.it) is built with the engine: real posts with `copy.json`, `facts.json`, captions and rendered reels in the Auxio repo (`social/content/approvati/`, `social/out/`), for example `2026-12-11-notizia-nebuly` (36.5 s reel, sources in facts.json). Confirmed usable on the landing.
- The bundled public example `examples/posts/compound-interest/`.
- No testimonials, user counts, benchmarks or press exist. Do not invent them.

## Product Principles

1. Show the transformation, don't describe it: input files on one side, the formats on the other.
2. Every claim has a source, on the page as in the posts.
3. Humans approve; agents critique. Never present the engine as autonomous posting.
4. The brand belongs to the project; the engine stays neutral.
