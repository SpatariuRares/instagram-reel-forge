"""Gli stati di un post (#408): bozza, approvato, pubblicato, una cartella di content/ per stato (i
nomi vengono da reelforge.toml, `[states]`). `approve` porta un post dalle bozze agli approvati,
`mark_published` dagli approvati ai pubblicati: spostano la cartella e, se content/ è un repo git,
committano e pushano lo spostamento (repository.py). Senza repo spostano e basta.

Un comando già fatto non fa niente e non fallisce; un post nello stato sbagliato (una bozza da
pubblicare, un post che non c'è) si ferma con `StateError`, che dice perché."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .paths import APPROVED, CONTENT, DRAFTS, PUBLISHED, STATES
from .repository import GIT, commit_and_push, tracked


class StateError(Exception):
    """Il post non c'è o non è nello stato da cui parte il comando: il messaggio dice dov'è."""


@dataclass(frozen=True)
class Move:
    """Com'è andato un comando: la cartella del post dopo, se l'ha spostata (`done`, False se era
    già lì) e, se commit o push non sono andati, il perché (`unsaved`: la cartella resta
    spostata, e si salva a mano)."""

    folder: Path
    done: bool
    unsaved: str | None = None

    def note(self, name: str) -> str:
        """Una riga per chi ha lanciato il comando."""
        state = self.folder.parent.name
        if not self.done:
            return f"{name}: è già in {state}/, niente da fare"
        if self.unsaved:
            return f"{name}: spostato in {state}/, ma non salvato ({self.unsaved}): salvalo a mano"
        return f"{name}: spostato in {state}/"


def approve(name: str, content: Path = CONTENT, git: Sequence[str] = GIT) -> Move:
    """Porta il post `name` (codice fiscale o slug) dalle bozze agli approvati."""
    return _advance(name, DRAFTS, APPROVED, "approvato", content, git)


def mark_published(name: str, content: Path = CONTENT, git: Sequence[str] = GIT) -> Move:
    """Porta il post `name`, appena uscito su Instagram, dagli approvati ai pubblicati."""
    return _advance(name, APPROVED, PUBLISHED, "pubblicato", content, git)


def _advance(
    name: str, source: str, target: str, verb: str, content: Path, git: Sequence[str]
) -> Move:
    """Sposta il post da `source` a `target`; da uno stato dopo `source` non fa niente."""
    state = next((s for s in STATES if (content / s / name).is_dir()), None)
    if state is None:
        raise StateError(f"{name}: non c'è in nessuno stato di {content} ({', '.join(STATES)})")
    if STATES.index(state) > STATES.index(source):
        return Move(content / state / name, done=False)
    if state != source:
        raise StateError(f"{name}: è in {state}/, il comando parte da {source}/")
    old, new = f"{source}/{name}", f"{target}/{name}"
    is_repo = (content / ".git").exists()
    # Una bozza mai committata non è nota a git: nel commit entra solo la cartella nuova.
    paths = [old, new] if is_repo and tracked(content, old, git) else [new]
    (content / target).mkdir(exist_ok=True)
    folder = (content / source / name).rename(content / new)
    if not is_repo:
        return Move(folder, done=True)
    return Move(folder, done=True, unsaved=commit_and_push(content, paths, f"{name}: {verb}", git))
