"""The frontier of a batch: which Post briefs are ready, blocked, in progress or done.

A Post brief is `<folder>/<id>/brief.md`, where `<folder>` is the renders folder (or the examples
folder, for a test post). It opens with a TOML header between two `+++` lines:

    +++
    id = "rent-or-buy"
    kind = "post"                  # post or resource
    type = "explainer"             # the post type; posts only
    formats = ["reel", "carousel"] # posts only
    blocked_by = ["winter-outfit"] # ids of other briefs
    status = "ready"               # ready, in-progress or done
    plan = "plans/2026-12-01.md"   # the Batch plan it came from; optional
    +++

A brief is ready when all its blockers are done and it is not done itself, blocked while any
blocker is not done, else in progress or done as its status says. Each problem of a header is one
line naming the brief and the field; any problem makes the exit code 1.

Usage: python frontier.py <folder> [--json]
Exit codes: 0 no problem, 1 problems in the briefs, 2 no such folder or bad arguments.
Standard library only.
"""

import argparse
import json
import sys
import tomllib
from pathlib import Path

KINDS = ("post", "resource")
STATUSES = ("ready", "in-progress", "done")
LABELS = {"ready": "ready", "blocked": "blocked", "in-progress": "in progress", "done": "done"}


class Problems(list):
    def add(self, brief: str, field: str, message: str) -> None:
        self.append({"brief": brief, "field": field, "message": message})


def read_header(path: Path) -> dict:
    """The TOML header of a brief; ValueError with the problem when it has none or is not TOML."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "+++":
        raise ValueError("no +++ header")
    try:
        end = next(n for n in range(1, len(lines)) if lines[n].strip() == "+++")
    except StopIteration:
        raise ValueError("no +++ header") from None
    try:
        return tomllib.loads("\n".join(lines[1:end]))
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"invalid TOML: {error}") from None


def is_strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def check(name: str, header: dict, problems: Problems) -> bool:
    """Add the problems of one header; True when it is valid enough to place in the frontier."""
    count = len(problems)
    required = ["id", "kind", "status", "blocked_by"]
    if header.get("kind") == "post":
        required[2:2] = ["type", "formats"]
    for field in required:
        if field not in header:
            problems.add(name, field, "missing required field")
            continue
        value = header[field]
        if field == "kind" and value not in KINDS:
            problems.add(name, field, f'unknown kind "{value}" (post or resource)')
        elif field == "status" and value not in STATUSES:
            problems.add(name, field, f'unknown status "{value}" (ready, in-progress or done)')
        elif field in ("id", "type") and not isinstance(value, str):
            problems.add(name, field, "must be a string")
        elif field in ("formats", "blocked_by") and not is_strings(value):
            problems.add(name, field, "must be a list of strings")
    if "plan" in header and not isinstance(header["plan"], str):
        problems.add(name, "plan", "must be a string")
    return len(problems) == count


def cycles(edges: dict[str, list[str]]) -> list[list[str]]:
    """Each blocking cycle once, as the path that closes it (a -> b -> a)."""
    found: list[list[str]] = []
    done: set[str] = set()
    path: list[str] = []

    def visit(node: str) -> None:
        if node in path:
            found.append(path[path.index(node) :] + [node])
            return
        if node in done or node not in edges:
            return
        path.append(node)
        for other in edges[node]:
            visit(other)
        path.pop()
        done.add(node)

    for start in edges:
        visit(start)
    return found


def frontier(folder: Path) -> dict:
    """Each valid brief under `folder` with its state, and the problems of the headers."""
    problems = Problems()
    headers: dict[str, tuple[Path, dict]] = {}
    valid: list[str] = []
    for path in sorted(folder.glob("*/brief.md")):
        name = path.parent.name
        try:
            header = read_header(path)
        except ValueError as error:
            problems.add(name, "header", str(error))
            continue
        if isinstance(header.get("id"), str):
            name = header["id"]
        headers[name] = (path, header)
        if check(name, header, problems):
            valid.append(name)

    edges: dict[str, list[str]] = {}
    for name, (_, header) in headers.items():
        blockers = header.get("blocked_by")
        if not is_strings(blockers):
            continue
        for other in blockers:
            if other not in headers:
                problems.add(name, "blocked_by", f'names no brief "{other}"')
        edges[name] = [other for other in blockers if other in headers]
    for loop in cycles(edges):
        problems.add(loop[0], "blocked_by", "cycle " + " -> ".join(loop))

    def done(name: str) -> bool:
        return name in headers and headers[name][1].get("status") == "done"

    briefs = []
    for name in sorted(valid):
        path, header = headers[name]
        if header["status"] in ("done", "in-progress"):
            state, waiting = header["status"], []
        else:
            waiting = [other for other in header["blocked_by"] if not done(other)]
            state = "blocked" if waiting else "ready"
        briefs.append(
            {
                "id": name,
                "kind": header["kind"],
                "status": header["status"],
                "state": state,
                "waiting_on": waiting,
                "path": str(path),
            }
        )
    return {"briefs": briefs, "problems": list(problems)}


def show(result: dict, folder: Path) -> None:
    for problem in result["problems"]:
        print(f"{problem['brief']}: {problem['field']}: {problem['message']}")
    if not result["briefs"] and not result["problems"]:
        print(f"no briefs in {folder}")
    for brief in result["briefs"]:
        line = f"{LABELS[brief['state']]:<12} {brief['id']}"
        if brief["kind"] == "resource":
            line += "  (resource)"
        if brief["waiting_on"]:
            line += f"  by {', '.join(brief['waiting_on'])}"
        print(line)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="List the Post briefs of a folder as ready, blocked, in progress or done."
    )
    parser.add_argument("folder", type=Path, help="the renders folder, or the examples folder")
    parser.add_argument("--json", action="store_true", help="print JSON for skills")
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        print(f"{args.folder}: no such folder", file=sys.stderr)
        return 2
    result = frontier(args.folder)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        show(result, args.folder)
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
