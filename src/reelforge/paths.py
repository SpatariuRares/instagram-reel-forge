"""Le cartelle e i nomi dei file. Quelle del progetto (contenuti, rese, prove, brand pack, stati)
vengono da reelforge.toml (config.py); quelle del motore (blocchi, formati, anteprima, asset)
stanno accanto al pacchetto."""

import re
from pathlib import Path

from .config import project

CONFIG = project()
SOCIAL = Path(__file__).resolve().parent.parent
# I token e i font del sito: finché non passano al brand pack (#401), dal frontend di Auxio.
FRONTEND = SOCIAL.parent / "frontend"
# Il catalogo dei blocchi (una cartella per blocco, il pacchetto blocks) e la pagina dei due
# formati, carosello e reel, con le regole comuni ai blocchi.
BLOCKS = SOCIAL / "blocks"
FORMATS = SOCIAL / "formats"
# Un post d'esempio per modello, con tutti i blocchi: build.py sync li rende in out/anteprima/.
PREVIEW = SOCIAL / "anteprima"
# Le fonti fisse dei blocchi: sagome (geo/), suoni e brani (audio/).
ASSETS = SOCIAL / "assets"
# Il brand pack del progetto: profilo e presentatrice.
BRAND = CONFIG.brand
# Quello che non si rigenera: per ogni post copy.json (i testi approvati) e facts.json (i dati della
# scheda e la ricerca, con le URL delle fonti), e l'ordine del calendario. È il clone del repo
# privato auxio-social-contenuti, ignorato qui: i post si salvano lì con commit diretti.
CONTENT = CONFIG.content
CALENDAR = CONTENT / "calendar.json"
# Ogni post sta in una cartella del suo stato: i testi ancora da approvare, quelli approvati che
# aspettano l'uscita, quelli usciti su Instagram.
DRAFTS, APPROVED, PUBLISHED = STATES = CONFIG.states
# Quello che si rigenera da content/ e dai modelli, non versionato: i progetti HyperFrames, le rese
# e i file da pubblicare.
OUT = CONFIG.renders
TO_PUBLISH = OUT / "da-pubblicare"
# Le prove (un caso di test per un controllo, un modello da provare): testi e rese insieme in
# examples/<nome>/, non versionata, mai in content/ o out/ coi post veri. build.py --esempio.
EXAMPLES = CONFIG.examples
# Il nome di un post: un codice fiscale (11 cifre o 16 caratteri) o lo slug di una spiegazione.
POST_NAME = re.compile(r"\d{11}|[A-Z0-9]{16}|[a-z0-9-]*[a-z][a-z0-9-]*")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def day_name(day: object, name: str) -> str:
    """Il nome di un post in un giorno, `<giorno>-<slug>`: la sua cartella in da-pubblicare/ (come
    la fa `calendar`) e il prefisso delle sue voci in coda (`<giorno>-<slug>-<tipo>`)."""
    return f"{day}-{slug(name)}"


def caption_file(folder: Path) -> Path:
    """La didascalia di un giorno in da-pubblicare/: `<cartella>-didascalia.txt`, dentro."""
    return folder / f"{folder.name}-didascalia.txt"


def post_folder(cf: str, content: Path = CONTENT) -> Path:
    """La cartella del post `cf` (codice fiscale o slug), in quella del suo stato. Senza, quella
    diretta in `content`: le prove di examples/ non hanno stati."""
    for state in STATES:
        if (folder := content / state / cf).is_dir():
            return folder
    return content / cf


def post_folders(content: Path = CONTENT) -> list[Path]:
    """Le cartelle di tutti i post (quelle con copy.json), di ogni stato."""
    patterns = ["*/copy.json", *(f"{state}/*/copy.json" for state in STATES)]
    return sorted(copy.parent for pattern in patterns for copy in content.glob(pattern))


def unapproved(cf: str, content: Path = CONTENT) -> str | None:
    """Perché il post non può ancora uscire: i suoi testi sono tra le bozze."""
    if post_folder(cf, content).parent.name == DRAFTS:
        return f"{cf}: è in {DRAFTS}/, esce solo da {APPROVED}/ (dopo il sì ai testi)"
    return None


def to_published(folder: Path, content: Path = CONTENT) -> Path:
    """Sposta in pubblicati/ il post appena visto su Instagram; restituisce la cartella nuova.
    Una prova di examples/, senza stati, resta dov'è."""
    if folder.parent.name not in STATES or folder.parent.name == PUBLISHED:
        return folder
    target = content / PUBLISHED / folder.name
    target.parent.mkdir(exist_ok=True)
    return folder.rename(target)
