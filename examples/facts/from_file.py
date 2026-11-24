"""An example source of facts for reelforge: it reads the facts of a post from a local JSON file
instead of a backend, to try the engine with nothing else.

    python3 from_file.py <facts.json> <post-id>

The file is a JSON object with one entry per post identifier, each the facts of that post (at
least `name` and `research`, a list of {fact, url}). The engine appends the post identifier to the
command of the post type (`facts_command` in reelforge.toml) and reads the facts on stdout; an
unknown identifier stops with a line on stderr. Standard library only, Python 3.9 or later.
"""

import json
import sys


def main(argv):
    if len(argv) != 2:
        sys.exit("usage: python3 from_file.py <facts.json> <post-id>")
    file, post_id = argv
    try:
        with open(file, encoding="utf-8") as found:
            posts = json.load(found)
    except (OSError, ValueError) as error:
        sys.exit(f"{file}: cannot be read as JSON ({error})")
    if not isinstance(posts, dict) or post_id not in posts:
        known = ", ".join(sorted(posts)) if isinstance(posts, dict) else "none"
        sys.exit(f"{file} has no facts for «{post_id}» (it has: {known or 'none'})")
    print(json.dumps(posts[post_id], ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
