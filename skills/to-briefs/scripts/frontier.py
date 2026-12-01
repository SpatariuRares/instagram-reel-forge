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
line naming the brief (its folder name) and the field; any problem makes the exit code 1. The `id`
must be the folder name and be used by one brief only. A brief whose header cannot be read, or
whose id is wrong, is reported once; the briefs it blocks stay blocked by it.

Given a Batch plan (`<renders>/plans/<date>.md`) instead of a folder, it reads the briefs of
`<renders>` and lists only those whose `plan` names that plan; briefs of other plans still block
and free them, and the problems of every brief are still reported.

Usage: python frontier.py <folder | plan> [--json]
Exit codes: 0 no problem, 1 problems in the briefs, 2 no such folder or plan, or bad arguments.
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


def problem(brief: str, field: str, message: str) -> dict:
    """One problem of a header: the brief (its folder name), the field and what is wrong."""
    return {"brief": brief, "field": field, "message": message}


def parse_header(text: str) -> tuple[dict, int]:
    """The TOML header of a brief's text and the index of its closing `+++` line (the header is
    lines 1 to that index, exclusive, of `text.splitlines()`); ValueError with the problem when
    it has none or is not TOML."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "+++":
        raise ValueError("no +++ header")
    try:
        end = next(n for n in range(1, len(lines)) if lines[n].strip() == "+++")
    except StopIteration:
        raise ValueError("no +++ header") from None
    try:
        return tomllib.loads("\n".join(lines[1:end])), end
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"invalid TOML: {error}") from None


def read_header(path: Path) -> dict:
    """The TOML header of a brief file; ValueError as `parse_header`."""
    return parse_header(path.read_text(encoding="utf-8"))[0]


def is_strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def check(name: str, header: dict, problems: list[dict]) -> bool:
    """Add the problems of one header; True when it is valid enough to place in the frontier."""
    count = len(problems)
    required = ["id", "kind", "status", "blocked_by"]
    if header.get("kind") == "post":
        required[2:2] = ["type", "formats"]
    for field in required:
        if field not in header:
            problems.append(problem(name, field, "missing required field"))
            continue
        value = header[field]
        if field == "kind" and value not in KINDS:
            message = f'unknown kind "{value}" (post or resource)'
        elif field == "status" and value not in STATUSES:
            message = f'unknown status "{value}" (ready, in-progress or done)'
        elif field in ("id", "type") and not isinstance(value, str):
            message = "must be a string"
        elif field in ("formats", "blocked_by") and not is_strings(value):
            message = "must be a list of strings"
        else:
            continue
        problems.append(problem(name, field, message))
    if "plan" in header and not isinstance(header["plan"], str):
        problems.append(problem(name, "plan", "must be a string"))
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


def names(folder: Path, header: dict, plan: Path) -> bool:
    """True when the header's `plan` is the Batch plan `plan` (a path relative to `folder`)."""
    value = header.get("plan")
    return isinstance(value, str) and (folder / value).resolve() == plan.resolve()


def frontier(folder: Path, plan: Path | None = None) -> dict:
    """Each valid brief under `folder` with its state, and the problems of the headers.

    With `plan`, only the briefs whose header names that Batch plan are listed; every brief of the
    folder still counts as a blocker, and every problem is still reported."""
    problems: list[dict] = []
    parsed: list[tuple[str, Path, dict]] = []
    broken: set[str] = set()  # briefs that exist but cannot be placed: blockers, never "no brief"
    for path in sorted(folder.glob("*/brief.md")):
        name = path.parent.name
        try:
            parsed.append((name, path, read_header(path)))
        except ValueError as error:
            problems.append(problem(name, "header", str(error)))
            broken.add(name)

    folders_of: dict[str, list[str]] = {}
    for name, _, header in parsed:
        if isinstance(header.get("id"), str):
            folders_of.setdefault(header["id"], []).append(name)

    headers: dict[str, tuple[Path, dict]] = {}
    valid: list[str] = []
    for name, path, header in parsed:
        brief_id = header.get("id")
        if isinstance(brief_id, str):
            others = [other for other in folders_of[brief_id] if other != name]
            if brief_id != name:
                problems.append(problem(name, "id", f'"{brief_id}" differs from the folder name'))
            if others:
                message = f'"{brief_id}" is also the id of {", ".join(others)}'
                problems.append(problem(name, "id", message))
            if brief_id != name or others:
                broken.add(name)
                continue
        headers[name] = (path, header)
        if check(name, header, problems):
            valid.append(name)

    edges: dict[str, list[str]] = {}
    for name, (_, header) in headers.items():
        blockers = header.get("blocked_by")
        if not is_strings(blockers):
            continue
        for other in blockers:
            if other not in headers and other not in broken:
                problems.append(problem(name, "blocked_by", f'names no brief "{other}"'))
        edges[name] = [other for other in blockers if other in headers]
    for loop in cycles(edges):
        problems.append(problem(loop[0], "blocked_by", "cycle " + " -> ".join(loop)))

    def done(name: str) -> bool:
        return name in headers and headers[name][1].get("status") == "done"

    briefs = []
    for name in sorted(valid):
        path, header = headers[name]
        if plan is not None and not names(folder, header, plan):
            continue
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
    return {"briefs": briefs, "problems": problems}


def show(result: dict, target: Path) -> None:
    for item in result["problems"]:
        print(f"{item['brief']}: {item['field']}: {item['message']}")
    if not result["briefs"] and not result["problems"]:
        print(f"no briefs in {target}")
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
    parser.add_argument(
        "target",
        type=Path,
        help="the renders folder, the examples folder, or a Batch plan under <renders>/plans/",
    )
    parser.add_argument("--json", action="store_true", help="print JSON for skills")
    args = parser.parse_args(argv)
    if args.target.is_dir():
        result = frontier(args.target)
    elif args.target.is_file():
        result = frontier(args.target.parent.parent, plan=args.target)
    else:
        print(f"{args.target}: no such folder or plan", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        show(result, args.target)
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
