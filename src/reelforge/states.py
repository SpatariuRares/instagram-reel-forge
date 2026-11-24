"""Gli stati di un post (#408): bozza, approvato, pubblicato, una cartella di content/ per stato (i
nomi vengono da reelforge.toml, `[states]`). `approve` porta un post dalle bozze agli approvati,
`mark_published` ai pubblicati, dagli approvati o dalle bozze (un post uscito a mano): spostano la
cartella e, se content/ è un repo git, committano e pushano lo spostamento (repository.py). Senza
repo spostano e basta.

Un comando già fatto (il post è già in quello stato o in uno dopo) non fa niente e non fallisce;
un post che non c'è, che non sta in nessuno stato o che sta in più d'uno, o un identificativo non
sicuro (facts.post_id_problem), si ferma con `StateError`, che dice perché, e non sposta niente.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .config import project
from .facts import post_id_problem
from .repository import GIT, commit_and_push, tracked


class StateError(Exception):
    """Il post non c'è, non sta in nessuno stato o sta in più d'uno, o l'identificativo non è
    sicuro: il messaggio dice perché."""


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


def approve(name: str, content: Path | None = None, git: Sequence[str] = GIT) -> Move:
    """Porta il post `name` (codice fiscale o slug) dalle bozze agli approvati, in `content` (i
    contenuti del progetto, senza)."""
    return _advance(name, project().approved, "approvato", content, git)


def mark_published(name: str, content: Path | None = None, git: Sequence[str] = GIT) -> Move:
    """Porta il post `name`, appena uscito su Instagram, tra i pubblicati: dagli approvati, o
    dalle bozze se è uscito senza passare dall'approvazione (a mano, da Business Suite)."""
    return _advance(name, project().published, "pubblicato", content, git)


def _advance(name: str, target: str, verb: str, content: Path | None, git: Sequence[str]) -> Move:
    """Sposta il post in `target` da uno stato prima; da `target` o da uno dopo non fa niente."""
    content = project().content if content is None else content
    states = project().states
    # Prima di ogni cartella: «""», «..» o «../x» uscirebbero dallo stato del post.
    if problem := post_id_problem(name):
        raise StateError(problem)
    found = [s for s in states if (content / s / name).is_dir()]
    if not found:
        raise StateError(f"{name}: non c'è in nessuno stato di {content} ({', '.join(states)})")
    if len(found) > 1:
        folders = ", ".join(str(content / s / name) for s in found)
        raise StateError(f"{name}: è in più stati ({folders}): tienine una cartella sola")
    (state,) = found
    if states.index(state) >= states.index(target):
        return Move(content / state / name, done=False)
    old, new = f"{state}/{name}", f"{target}/{name}"
    is_repo = (content / ".git").exists()
    # Una bozza mai committata non è nota a git: nel commit entra solo la cartella nuova.
    paths = [old, new] if is_repo and tracked(content, old, git) else [new]
    (content / target).mkdir(exist_ok=True)
    folder = (content / old).rename(content / new)
    if not is_repo:
        return Move(folder, done=True)
    return Move(folder, done=True, unsaved=commit_and_push(content, paths, f"{name}: {verb}", git))
