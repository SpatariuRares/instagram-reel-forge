"""Le cartelle di social/ e i nomi dei file."""

import re
from pathlib import Path

SOCIAL = Path(__file__).resolve().parent.parent
FRONTEND = SOCIAL.parent / "frontend"
TEMPLATES = SOCIAL / "templates"
# Le fonti fisse dei modelli: sagome (geo/), suoni e brani (audio/), profilo e presentatrice
# (brand/).
ASSETS = SOCIAL / "assets"
# Quello che non si rigenera: per ogni post copy.json (i testi approvati) e facts.json (i dati della
# scheda e la ricerca, con le URL delle fonti), e l'ordine del calendario. È il clone del repo
# privato auxio-social-contenuti, ignorato qui: i post si salvano lì con commit diretti.
CONTENT = SOCIAL / "content"
CALENDAR = CONTENT / "calendar.json"
# Quello che si rigenera da content/ e dai modelli, non versionato: i progetti HyperFrames, le rese
# e i file da pubblicare.
OUT = SOCIAL / "out"
TO_PUBLISH = OUT / "da-pubblicare"
# Le prove (un caso di test per un controllo, un modello da provare): testi e rese insieme in
# examples/<nome>/, non versionata, mai in content/ o out/ coi post veri. build.py --esempio.
EXAMPLES = SOCIAL / "examples"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
