"""Set the status of one Post brief: `ready`, `in-progress` or `done`.

`prepare-post` sets a brief to `in-progress` when it starts the post and to `done` when the owner
approves it; a resource is set to `done` by whoever made it. Only the `status` line of the TOML
header between the two `+++` lines changes; the rest of the file stays as it is.

Usage: python brief_status.py <brief.md> <ready|in-progress|done>
Prints `<id>: <old> -> <new>`.
Exit codes: 0 set, 1 the brief has no valid header or status line, 2 no such file or bad arguments.
Standard library only.
"""

import argparse
import re
import sys
from pathlib import Path

from frontier import STATUSES, read_header

STATUS_LINE = re.compile(r'^(\s*status\s*=\s*)"[^"]*"(.*)$')


def set_status(path: Path, status: str) -> tuple[str, str]:
    """Rewrite the header's status line; (id, old status). ValueError with the problem."""
    header = read_header(path)
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    end = next(n for n in range(1, len(lines)) if lines[n].strip() == "+++")
    for n in range(1, end):
        match = STATUS_LINE.match(lines[n].rstrip("\r\n"))
        if match:
            ending = lines[n][len(lines[n].rstrip("\r\n")) :]
            lines[n] = f'{match.group(1)}"{status}"{match.group(2)}{ending}'
            break
    else:
        raise ValueError("no status line in the header")
    path.write_text("".join(lines), encoding="utf-8")
    return str(header.get("id", path.parent.name)), str(header.get("status"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Set the status of one Post brief.")
    parser.add_argument("brief", type=Path, help="the brief.md to change")
    parser.add_argument("status", choices=STATUSES, help="the new status")
    args = parser.parse_args(argv)
    if not args.brief.is_file():
        print(f"{args.brief}: no such file", file=sys.stderr)
        return 2
    try:
        brief_id, old = set_status(args.brief, args.status)
    except ValueError as error:
        print(f"{args.brief}: {error}", file=sys.stderr)
        return 1
    print(f"{brief_id}: {old} -> {args.status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
