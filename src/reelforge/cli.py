"""La riga di comando del motore (#410): i comandi che fanno un post, dalla configurazione
(reelforge.toml, trovato risalendo dalla cartella corrente) e dal brand pack, senza niente della
pubblicazione (coda, calendario, studio, che sono del progetto). `reelforge <comando>` (o
`python -m reelforge <comando>`); un progetto la allarga coi comandi suoi (run, options).

    facts <tipo> <id>       # facts.json del post dalla fonte del suo tipo (post_types di
                            # reelforge.toml), tra le bozze o nella cartella del suo stato
    sync                    # l'anteprima dei modelli, con tutti i blocchi: l'esempio di ogni
                            # modello in out/anteprima/<modello>/
    riferimento             # riscrive folders.reference, la copia dei progetti degli esempi
                            # con cui il test del riferimento li confronta
    check <nome>            # solo le regole su copy.json e facts.json, senza comporre
    fill <nome>             # i blocchi del post in out/<nome>/ (carousel/, reel/)
    render <nome>           # fill, controllo, poi in out/<nome>/ reel.mp4, post-N.jpg e
                            # caption.txt; audio al livello dei social, si ferma se il reel è lento
    render <nome> reel|carosello|didascalia  # solo quel pezzo
    approve <nome>          # dopo il sì ai testi: dalle bozze agli approvati, con commit e push
                            # nel repo dei contenuti (senza repo git sposta e basta)
    mark-published <nome>   # il post uscito tra i pubblicati, con commit e push
    motion <reel.mp4>       # tratti fermi, colpi e soglie di un reel
    livello <reel.mp4>      # il volume di un reel (LUFS e picco), così com'è
    illustrazione <nome> "<soggetto>"  # l'illustrazione di una slide con Codex, tra le bozze del
                            # brand pack; nel post solo se approvata
    immagine <tipo> <nome> <prompt.txt> [riferimenti…]  # un'immagine qualsiasi, tra le bozze
                            # del brand pack: fogli (della presentatrice), meme o illustrazioni
    outfit <foglio> <nome>  # (dipendenze in più) dal foglio 3×2 le pose scontornate
    espressioni <foglio> <outfit> <1-4>  # le sei espressioni a mezzo busto del foglio n
    hook-check              # (the Claude Code plugin hook) `check` on the post of the file in
                            # the PostToolUse payload on stdin; exit 2 with the broken rules

Con `--esempio` testi e rese stanno tutti in examples/<nome>/, mai coi post veri; con
`--content=<dir>` e `--out=<dir>` contenuti e rese scelti al posto di quelli del progetto.
"""

import sys
from collections.abc import Callable
from pathlib import Path

from . import brand, hook, images, loudness, motion, outfit, paths, states
from .config import ConfigError, project
from .content import composed
from .facts import FactsError
from .facts import write as write_facts
from .reference import write as write_reference
from .render import CAPTION, PARTS, prepare, preview, render

USAGE = __doc__
# Le opzioni del motore: la prova e le cartelle scelte.
EXAMPLE = "--esempio"
FOLDERS = ("--content=", "--out=")


def ready() -> None:
    """Legge reelforge.toml e il brand pack prima di ogni comando: senza, o con un campo che manca,
    il comando si ferma con una riga e non scrive niente."""
    try:
        project()
        brand.current()
    except ConfigError as error:
        sys.exit(str(error))


def options(argv: list[str]) -> tuple[list[str], Path, Path]:
    """Gli argomenti senza le opzioni del motore, e le cartelle dei contenuti e delle rese che
    dicono: quelle del progetto, examples/ per una prova (`--esempio`), o quelle scelte (lo
    studio, da un worktree, dà quelle del checkout principale). Le opzioni che non conosce
    restano negli argomenti."""
    content, out = (paths.EXAMPLES, paths.EXAMPLES) if EXAMPLE in argv else (None, None)
    chosen = [arg for arg in argv if arg.startswith(FOLDERS)]
    for arg in chosen:
        name, _, path = arg.removeprefix("--").partition("=")
        content, out = (Path(path), out) if name == "content" else (content, Path(path))
    rest = [arg for arg in argv if arg != EXAMPLE and arg not in chosen]
    return rest, paths.CONTENT if content is None else content, paths.OUT if out is None else out


def checked(cf: str, content: Path) -> str:
    """`check`: le regole su copy.json e facts.json del post, senza comporre i progetti; si ferma
    col perché se non tornano, se no la riga da stampare."""
    composed(cf, content)
    return f"{cf}: le regole tornano"


def run(args: list[str], content: Path, out: Path) -> bool:
    """Il comando del motore in `args`, su `content` e `out`; False se non è un suo comando."""
    match args:
        case ["sync"]:
            preview()
        case ["riferimento"]:
            try:
                print(write_reference())
            except ConfigError as error:
                sys.exit(str(error))
        case ["facts", post_type, post_id]:
            try:
                print(write_facts(project(), post_type, post_id, brand.current().facts))
            except FactsError as error:
                sys.exit(str(error))
        case ["check", cf]:
            print(checked(cf, content))
        case ["fill", cf]:
            prepare(cf, content, out)
        case ["render", cf]:
            prepare(cf, content, out)
            render(cf, content, out)
            print(out / cf)
        case ["render", cf, part] if part in PARTS:
            # La didascalia viene da copy.json e facts.json: niente progetti da comporre.
            if PARTS[part] != CAPTION:
                prepare(cf, content, out)
            render(cf, content, out, [PARTS[part]])
            print(out / cf)
        case ["approve", name]:
            _state(states.approve, name, content)
        case ["mark-published", name]:
            _state(states.mark_published, name, content)
        case ["motion", reel]:
            print(motion.report(motion.motion(Path(reel))))
        case ["livello", reel]:
            print(loudness.report(loudness.measure(Path(reel))))
        case ["illustrazione", name, subject]:
            print(images.illustration(name, subject))
        case ["immagine", kind, name, prompt, *references] if kind in images.KINDS:
            drawn = [Path(r) for r in references]
            print(images.generate(Path(prompt).read_text(), drawn, name, images.drafts() / kind))
        case ["outfit", sheet, name]:
            outfit.outfit(Path(sheet), name)
        case ["espressioni", sheet, name, number] if number in ("1", "2", "3", "4"):
            outfit.expressions(Path(sheet), name, int(number))
        case _:
            return False
    return True


def main(argv: list[str] | None = None) -> None:
    """Il punto d'ingresso del motore, il comando `reelforge`: un comando (senza argomenti, quelli
    della riga di comando), o l'elenco dei comandi."""
    argv = sys.argv[1:] if argv is None else argv
    # The plugin hook finds its project from the edited file, not from the current folder.
    if argv == ["hook-check"]:
        hook.main()
    ready()
    args, content, out = options(argv)
    if not run(args, content, out):
        sys.exit(USAGE)


def _state(command: Callable[[str, Path], states.Move], name: str, content: Path) -> None:
    """`approve` o `mark-published`: una riga su cosa è successo. Uno stato sbagliato, o uno
    spostamento non salvato nel repo dei contenuti, ferma il comando con il perché."""
    try:
        move = command(name, content)
    except states.StateError as error:
        sys.exit(str(error))
    if move.unsaved:
        sys.exit(move.note(name))
    print(move.note(name))
