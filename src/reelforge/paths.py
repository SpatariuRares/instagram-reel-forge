"""Le cartelle e i nomi dei file. Quelle del progetto (contenuti, rese, prove, brand pack, stati)
vengono da reelforge.toml (config.py), letto al primo uso e non all'import (#410): importare il
motore non legge niente. Quelle del motore (blocchi, formati, anteprima, asset) stanno accanto al
pacchetto."""

import re
from pathlib import Path

from .config import project

SOCIAL = Path(__file__).resolve().parent.parent
# Il catalogo dei blocchi (una cartella per blocco, il pacchetto blocks) e la pagina dei due
# formati, carosello e reel, con le regole comuni ai blocchi.
BLOCKS = SOCIAL / "blocks"
FORMATS = SOCIAL / "formats"
# Un post d'esempio per modello, con tutti i blocchi: build.py sync li rende in out/anteprima/.
PREVIEW = SOCIAL / "anteprima"
# Le fonti fisse dei blocchi del motore: il CSS comune (base.css), suoni e brani (audio/).
ASSETS = SOCIAL / "assets"
# Le cartelle del progetto, da reelforge.toml, lette quando servono (`paths.CONTENT`):
# - BRAND, il brand pack (brand.toml, letto da brand.py): nome e logo, token, font, suoni e la
#   presentatrice;
# - CONTENT, quello che non si rigenera: per ogni post copy.json (i testi approvati) e facts.json
#   (i dati e la ricerca, con le URL delle fonti). Per Auxio è il clone del repo privato
#   auxio-social-contenuti, ignorato qui: i post si salvano lì con commit diretti;
# - DRAFTS, APPROVED, PUBLISHED (STATES, in quest'ordine): ogni post sta in una cartella del suo
#   stato, i testi ancora da approvare, quelli approvati che aspettano l'uscita, quelli usciti;
# - OUT, quello che si rigenera da content/ e dai modelli, non versionato: i progetti HyperFrames
#   e le rese;
# - EXAMPLES, le prove (un caso di test per un controllo, un modello da provare): testi e rese
#   insieme in examples/<nome>/, mai in content/ o out/ coi post veri (--esempio).
_FROM_CONFIG = {
    "BRAND": lambda config: config.brand,
    "CONTENT": lambda config: config.content,
    "DRAFTS": lambda config: config.drafts,
    "APPROVED": lambda config: config.approved,
    "PUBLISHED": lambda config: config.published,
    "STATES": lambda config: config.states,
    "OUT": lambda config: config.renders,
    "EXAMPLES": lambda config: config.examples,
}


def __getattr__(name: str) -> object:
    """Le cartelle del progetto, da reelforge.toml al primo uso (PEP 562)."""
    if name in _FROM_CONFIG:
        return _FROM_CONFIG[name](project())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def post_folder(cf: str, content: Path | None = None) -> Path:
    """La cartella del post `cf` (codice fiscale o slug), in quella del suo stato. Senza, quella
    diretta in `content` (quella del progetto, senza): le prove di examples/ non hanno stati."""
    content = project().content if content is None else content
    for state in project().states:
        if (folder := content / state / cf).is_dir():
            return folder
    return content / cf


def post_folders(content: Path | None = None) -> list[Path]:
    """Le cartelle di tutti i post (quelle con copy.json), di ogni stato, in `content` (quella del
    progetto, senza)."""
    content = project().content if content is None else content
    patterns = ["*/copy.json", *(f"{state}/*/copy.json" for state in project().states)]
    return sorted(copy.parent for pattern in patterns for copy in content.glob(pattern))
