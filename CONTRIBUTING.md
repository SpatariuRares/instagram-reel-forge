# Contributing to ReelForge

Start from `develop` and keep each change focused. The Engine and contributor-facing artifacts
(code, comments, documentation, CLI messages and commits) are written in English; sample post
content can use a supported content language.

## Set up a development checkout

Prerequisites: Git, [uv](https://docs.astral.sh/uv/), and Python 3.14 or later.
From a directory where you keep source checkouts:

```sh
git clone https://github.com/SpatariuRares/instagram-reel-forge.git
cd instagram-reel-forge
git switch develop
git switch -c feat/your-change
uv sync --locked
uv run reelforge --help
```

Run subsequent commands from this repository root. `uv sync --locked` installs the package
and development tools in `.venv`; `uv run` uses that environment. Do not put keys, private
brand assets, generated renders or consumer-specific configuration in a contribution.

## Check your change

```sh
uv run ruff check .
uv run ruff format --check .
uv run python -m unittest discover -s tests -t .
```

Use `uv run ruff format .` to apply formatting before the final checks. Add a regression test
for behavior changes and run the relevant test module while iterating. The default test
project is the root `reelforge.toml` and `tests/fixture/brand/`; use a separate empty folder
for the [README quickstart](README.md#quickstart-render-the-bundled-example).

The real-render test needs Node.js/npm (`npx`), `ffmpeg` and `ffprobe` on PATH:

```sh
uv run python -m unittest tests.test_e2e
```

It renders bundled inputs without AI-provider credentials. It is skipped when these executables
are missing; when present, it may download the pinned HyperFrames and browser dependencies
and render real media. A skip is not render proof. To verify a release's installed CLI, also
follow the README from a clean directory and inspect media, caption and Handoff.

If you intentionally change composition, regenerate the reference projects with
`uv run reelforge reference` and review every generated diff in `tests/riferimento/hyperframes/`.
Do not regenerate references just to hide a failing test.

For plugin changes, if Claude Code is installed:

```sh
claude plugin validate .
claude --plugin-dir .
```

Validation checks metadata; local loading lets you exercise the plugin. The plugin calls
`reelforge` on PATH, so activate the development environment (`. .venv/bin/activate`) before
launching Claude Code when testing this checkout's engine rather than a globally installed one.

## Submit a contribution, not a release

Use English Conventional Commit messages, for example `fix: preserve caption line breaks` or
`docs: clarify the example render`. Open pull requests against `develop`, with the reason for
the change, observed checks and any skipped or failing checks. Never include credentials or
private audit evidence in a public issue, commit or pull request.

`main` is for releases, not ordinary development. A contribution does not authorize publishing
a tag, package, marketplace update, GitHub release or repository visibility change. Maintainers
coordinate the package/plugin version, annotated `v*` tag, release notes and clean tagged CLI
and plugin smoke tests separately. The intended `v0.3.0` README pin is pending final preflight;
do not claim it exists or change older release tags to make an example pass.
