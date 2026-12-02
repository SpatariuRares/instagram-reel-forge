"""The Instagram content engine (instagram-reel-forge): from copy.json and facts.json to
HyperFrames projects and renders, with the blocks, the models and the brand pack of the project.
The project imports from the public API for its code, brand pack and publishing, or from
cli_extension for its command wrapper. The rest is internal (tests/test_engine.py).

    api        the public API for project code and brand packs
    cli_extension  the public CLI helpers for project-owned command wrappers
    cli        the installed Engine command line (`reelforge`, `python -m reelforge`)
    config     the project configuration, reelforge.toml: folders, states, page, language,
               formats, post types; read on first use, not on import
    language   the content language of the posts and the fixed texts the engine writes in it
    brand      the brand pack, brand.toml: name and logo, tokens, fonts, sounds, the presenter
    brand_texts  the texts of the brand pack: hashtags, closing, emoji, phrases to avoid, voice,
               extra rules
    paths      the folders (the project's from config, on first use) and the file names
    states     the states of a post: approve and mark_published move, commit and push
    repository commit and push of the changed files of the content repo
    facts      facts.json from the source of the post type, with the core of the facts checked
    content    the texts and facts of a post: copy.json composed with facts.json
    texts      the text rules shared by all blocks: words, figures, sources, reading time
    models     the models: the explainer and those of the brand pack, sequences of blocks
    rules      the rules of the models (order, how many slides, neighbouring backgrounds, reel
               length)
    checks     project-declared check commands run by `reelforge check` after the engine rules
    compose    the Scene Plans of a post, as data: slides, scenes, timing, cuts, sounds
    renderer   the Renderer of the project (`providers.renderer`), which gets the Scene Plans
    hyperframes  the HyperFrames Renderer: pages, check, MP4 and slides of the projects
    assets     tokens, fonts, sounds and music of the brand pack copied into the projects
    presenter  the presenter of the explainers: poses by role, outfits, fallback without one
    render     from copy.json to the projects, through the Renderer, then MP4, JPEG and
               caption; the preview
    reference  the reference of the example projects: comparison with a diff and update
    motion     the still stretches and the beats of a reel, and the thresholds under which it is
               slow
    loudness   the loudness of a reel after the render: EBU R128 measure and correction to the
               social level
    images     the brand pack images with Codex: illustrations, memes, presenter sheets

Package data: the catalog of the blocks, reelforge.blocks (one folder per block, with its rules
and its measures and, in a folder per Renderer, its templates), to which the brand pack blocks are
added; the page of each format, formats/<format>/<renderer>/; one example post per engine model,
examples/; the shared CSS and the sound effects, assets/.

One-off, with extra dependencies (`instagram-reel-forge[outfit]`): outfit (the presenter poses
from a ChatGPT sheet).
"""
