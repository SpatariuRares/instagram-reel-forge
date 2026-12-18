"""The states of a post: draft, approved, published, one folder of content/ per state (the
names come from reelforge.toml, `[states]`). `approve` takes a post from the drafts to the
approved, `mark_published` to the published, from the approved or from the drafts (a post
published by hand): they move the folder and, if content/ is a git repo, commit and push the move
(repository.py). Without a repo of its own (content/ inside the project's repo, or no repo) they
just move, and say that nothing was committed.

A command already done (the post is already in that state or a later one) does nothing and does
not fail; a post that does not exist, that is in no state or in more than one, or an unsafe
identifier (facts.post_id_problem), stops with `StateError`, which says why, and moves nothing.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .config import project
from .facts import post_id_problem
from .repository import GIT, commit_and_push, tracked


class StateError(Exception):
    """The post does not exist, is in no state or in more than one, or the identifier is not safe:
    the message says why."""


NOT_COMMITTED = "not committed: the content folder is not a git repo of its own, commit it by hand"


@dataclass(frozen=True)
class Move:
    """How a command went: the folder of the post afterwards, whether it moved it (`done`, False
    if it was already there) and, if commit or push failed, why (`unsaved`: the folder stays
    moved, and is saved by hand)."""

    folder: Path
    done: bool
    unsaved: str | None = None
    # False when content/ is not a git repo of its own (a plain folder, or a folder inside the
    # project's repo): the move is not committed, and the note says so.
    committed: bool = True

    def note(self, name: str) -> str:
        """One line for whoever ran the command."""
        state = self.folder.parent.name
        if not self.done:
            return f"{name}: already in {state}/, nothing to do"
        if self.unsaved:
            return f"{name}: moved to {state}/, but not saved ({self.unsaved}): save it by hand"
        if not self.committed:
            return f"{name}: moved to {state}/, {NOT_COMMITTED}"
        return f"{name}: moved to {state}/"


def approve(name: str, content: Path | None = None, git: Sequence[str] = GIT) -> Move:
    """Takes the post `name` (an identifier or a slug) from the drafts to the approved, in
    `content` (the project content, without)."""
    return _advance(name, project().approved, "approved", content, git)


def mark_published(name: str, content: Path | None = None, git: Sequence[str] = GIT) -> Move:
    """Takes the post `name`, just published on Instagram, to the published: from the approved,
    or from the drafts if it went out without approval (by hand, from Business Suite)."""
    return _advance(name, project().published, "published", content, git)


def _advance(name: str, target: str, verb: str, content: Path | None, git: Sequence[str]) -> Move:
    """Moves the post to `target` from an earlier state; from `target` or a later one it does
    nothing."""
    content = project().content if content is None else content
    states = project().states
    # Before any folder: «""», «..» or «../x» would leave the state of the post.
    if problem := post_id_problem(name):
        raise StateError(problem)
    found = [s for s in states if (content / s / name).is_dir()]
    if not found:
        raise StateError(f"{name}: not in any state of {content} ({', '.join(states)})")
    if len(found) > 1:
        folders = ", ".join(str(content / s / name) for s in found)
        raise StateError(f"{name}: in more than one state ({folders}): keep a single folder")
    (state,) = found
    if states.index(state) >= states.index(target):
        return Move(content / state / name, done=False)
    old, new = f"{state}/{name}", f"{target}/{name}"
    is_repo = (content / ".git").exists()
    # A draft never committed is unknown to git: only the new folder goes into the commit.
    paths = [old, new] if is_repo and tracked(content, old, git) else [new]
    (content / target).mkdir(exist_ok=True)
    folder = (content / old).rename(content / new)
    if not is_repo:
        return Move(folder, done=True, committed=False)
    return Move(folder, done=True, unsaved=commit_and_push(content, paths, f"{name}: {verb}", git))
