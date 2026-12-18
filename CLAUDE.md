# ReelForge engine

- Tests: `unset VIRTUAL_ENV && uv run python -m unittest discover -s tests -t .` (unittest, not
  pytest). While working run only the touched file (`… unittest tests.test_<name>`); the full suite
  (~100 s) once, before the commit.
- Once per clone: `git config core.hooksPath .githooks` (ruff before every commit).
- CLI tests on a temporary project: `HandoffProjectTest` in `tests/test_handoff.py`; read its
  docstring first.
- A new key or table of `reelforge.toml` or `brand.toml` goes in the docstring of `config.py` or
  `brand.py`, the README and `reelforge --help` when it is a command; `tests/test_docs.py` checks
  the README.
- Releases: the `/release` skill.
