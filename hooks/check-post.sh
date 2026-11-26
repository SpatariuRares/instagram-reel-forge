#!/usr/bin/env bash
# PostToolUse hook of the instagram-reel-forge plugin (#413). After a Write or Edit of a post's
# copy.json or facts.json, `reelforge hook-check` runs `reelforge check` on that post when the
# file is inside the content or examples folders of the project's reelforge.toml
# (src/reelforge/hook.py). Exit 0 and silent when valid or outside content, exit 0 with stderr
# when extra project checks could not run, exit 2 with broken rules or failing checks on stderr.
set -u
input=$(cat)
# Only payloads that edit a copy.json or facts.json reach reelforge.
[[ $input =~ \"file_path\"[[:space:]]*:[[:space:]]*\"[^\"]*(copy|facts)\.json\" ]] || exit 0
if ! command -v reelforge >/dev/null 2>&1; then
  manifest="$(dirname "$0")/../.claude-plugin/plugin.json"
  version=$(sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p' "$manifest" 2>/dev/null | head -n 1)
  {
    echo "instagram-reel-forge: the reelforge command is not on PATH, so the post was not checked."
    echo "Install it at the plugin's version:"
    echo "  uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v${version:-<version>}"
  } >&2
  exit 2
fi
printf '%s' "$input" | reelforge hook-check
