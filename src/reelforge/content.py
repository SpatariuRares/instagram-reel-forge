"""I testi e i fatti di un post: facts.json dall'API locale, copy.json scritto con la skill, e il
post composto dai due, con la didascalia."""

import json
import re
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from blocks import CATALOG
from blocks.copertina import SECONDS as COVER_SECONDS
from blocks.gancio import HOOK_SECONDS, hook_seconds

from .models import EXPLAINER, SPIEGAZIONE
from .paths import CONTENT, DRAFTS, post_folder
from .rules import caption_problems, explainer_problems, slides_of

# copy.json è la parte creativa: queste chiavi ci sono sempre. Il resto (nome, luogo, regione,
# sito, pin) viene da facts.json, e copy.json lo sovrascrive solo quando serve (la presentazione).
FIELDS = ("hook", "emoji", "what")
# Una spiegazione («Cos'è una startup innovativa», `"format": "explainer"`) non parla di una
# startup: facts.json ha solo la ricerca (`research`), il modello è «spiegazione» (models.py), e
# copy.json ha il resto, con le fonti nella didascalia.
EXPLAINER_FIELDS = ("name", "hook", "emoji", "slides", "caption", "reel_seconds")
# I tipi di contenuto che una voce del calendario può avere: il reel e il post (un'immagine o, per i
# contenuti di prima, un carosello).
KINDS = ("post", "reel")
# I tipi di una voce che non li scrive (`kinds` in calendar.json): solo il reel. Il carosello
# gemello del reel non si fa più (decisione del 2026-11-14): un post esce solo se la voce lo chiede.
DEFAULT_KINDS = ("reel",)
API = "http://localhost:8000/api"
# I Comuni col nome di tutti i giorni, non quello ufficiale del Registro (README, «Tono»).
COMMON_NAMES = {"Reggio nell'Emilia": "Reggio Emilia", "Reggio di Calabria": "Reggio Calabria"}
REGION_NAMES = {"VALLE D'AOSTA/VALLÉE D'AOSTE": "Valle d'Aosta", "VALLE D'AOSTA": "Valle d'Aosta"}
CLOSING = "Ogni giorno una startup italiana da scoprire: seguici! 🗺️ La mappa è su auxio.it"
HASHTAGS = "#startupitaliane #startupinnovative #lavoroinstartup #auxio"
# Una Startup segnalata (ADR-0015) non è nel Registro, e una PMI innovativa o un incubatore sono
# in un'altra sezione (ADR-0016): nessuna delle due è una startup innovativa per legge.
REPORTED_HASHTAGS = "#startupitaliane #lavoroinstartup #auxio"
# Le emoji (e i loro modificatori): nelle grafiche l'emoji del settore è un adesivo a parte.
EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿️‍]+")


def first_scene(copy: dict | None) -> float:
    """Quanto dura la prima scena del reel, in secondi, da copy.json (anche non composto): il
    gancio di una startup, lungo il tempo di leggerlo senza le emoji (blocks/gancio, lo stesso della
    resa), o la copertina di una spiegazione, quella fissa o l'immagine che la fa (lo dice il suo
    blocco). La usa la copertina della coda. Senza copy.json (None: un giorno che il calendario non
    ha) la più corta, che va bene per ogni reel; con un copy.json senza gancio, la copertina fissa,
    come per una spiegazione."""
    if copy is None:
        return min(HOOK_SECONDS[0], COVER_SECONDS)
    if copy.get("format") == EXPLAINER:
        cover = SPIEGAZIONE.reel(copy)[0]
        return CATALOG[cover["kind"]].seconds(cover, copy)
    if not copy.get("hook"):
        return COVER_SECONDS
    return hook_seconds(_hook_text(copy["hook"]))


def _hook_text(hook: str) -> str:
    """Il gancio senza le emoji: nelle grafiche l'emoji è un adesivo a parte."""
    return EMOJI.sub("", hook).strip()


def get_json(path: str):
    with urllib.request.urlopen(f"{API}{path}", timeout=60) as response:
        return json.load(response)


def facts(cf: str) -> None:
    """La scheda della startup (le regole di pubblicazione le applica l'API) e i suoi punti dal
    catalogo, in facts.json. Le ricerche già annotate in `research` e il profilo Instagram trovato
    sul sito (`instagram_site`) restano."""
    detail = get_json(f"/startups/{cf}")
    if detail.get("site") is None or detail.get("description") is None:
        sys.exit(f"{cf}: senza sito mostrato o descrizione la startup non va bene (skill, passo 1)")
    catalog = get_json("/startups")
    points = [
        f["geometry"]["coordinates"] for f in catalog["features"] if f["properties"]["cf"] == cf
    ]
    offices = [p for p in detail["locations"] if p["reliability"] != "municipality"]
    # Ogni luogo con la regione della sua Sede: una startup può averne in più regioni.
    regions = {p["municipality"]: p.get("region") for p in offices if p.get("municipality")}
    fallback = COMMON_NAMES.get(detail["municipality"].title(), detail["municipality"].title())
    places = [COMMON_NAMES.get(name, name) for name in sorted(regions)] or [fallback]
    place_regions = {
        COMMON_NAMES.get(name, name): region or detail["region"] for name, region in regions.items()
    } or {fallback: detail["region"]}
    presentation = detail.get("presentation")
    links = detail["communicated"]["catalog"].get("links", {}).get("value", {})
    # Una startup nuova comincia tra le bozze; una già scritta resta nella cartella del suo stato.
    folder = post_folder(cf, CONTENT)
    target = (folder if folder.is_dir() else CONTENT / DRAFTS / cf) / "facts.json"
    previous = json.loads(target.read_text()) if target.exists() else {}
    target.parent.mkdir(parents=True, exist_ok=True)
    found = {
        "cf": cf,
        "name": detail["name"],
        # Segnalata (ADR-0015) o trovata (#379): fuori dal Registro, i testi non la chiamano
        # startup innovativa.
        "reported": detail.get("reported", False) or detail.get("origin", "registry") != "registry",
        # La sezione del Registro (ADR-0016): solo `startup` è una startup innovativa.
        "section": detail.get("section", "startup"),
        "places": places,
        "region": detail["region"],
        "place_regions": place_regions,
        "what": presentation["text"] if presentation else detail["description"]["text"],
        "description_source": "startup" if presentation else "ai",
        "site": detail["site"]["url"],
        "instagram": links.get("instagram"),
        # Le foto dei Dati comunicati, le sole che un post può mostrare (slide «foto»).
        "photos": detail["communicated"]["catalog"].get("photos", {}).get("value", []),
        "points": points,
        "research": previous.get("research", []),
    }
    if "instagram_site" in previous:
        found["instagram_site"] = previous["instagram_site"]
    target.write_text(json.dumps(found, ensure_ascii=False, indent=2))
    print(target)


def region_name(key: str) -> str:
    return REGION_NAMES.get(key, key.title())


def spoken(names: list[str]) -> str:
    """Luoghi o regioni come si dicono: «Bologna, Firenze e Imola», non «Bologna e Firenze e
    Imola»."""
    return " e ".join(filter(None, [", ".join(names[:-1]), *names[-1:]]))


def composed(cf: str, folder: Path = CONTENT, copy: dict | None = None) -> dict:
    """copy.json completato da facts.json, tutti e due nella cartella del post (`post_folder`): le
    variabili dei modelli e la didascalia. Una spiegazione ha già tutto in copy.json. Con `copy`,
    quello al posto di copy.json: lo studio controlla una didascalia prima di scriverla."""
    saved = post_folder(cf, folder)
    if copy is None:
        copy = json.loads((saved / "copy.json").read_text())
    if copy.get("format") == EXPLAINER:
        missing = [field for field in EXPLAINER_FIELDS if not copy.get(field)]
        if missing:
            sys.exit(f"copy.json di {cf} senza {', '.join(missing)}")
        known = saved / "facts.json"
        research = json.loads(known.read_text()).get("research", []) if known.exists() else []
        problems = explainer_problems(copy["slides"], research, copy["reel_seconds"])
        problems += caption_problems(copy["caption"])
        # Le illustrazioni approvate stanno accanto a copy.json, dove le copia la resa.
        images = [saved / str(slide["image"]) for slide in copy["slides"] if "image" in slide]
        problems += [f"{image.name} non è in {saved}" for image in images if not image.is_file()]
        if problems:
            sys.exit(f"le slide di {copy['name']} non vanno:\n" + "\n".join(problems))
        return copy | {
            "research": research,
            "hook_text": _hook_text(copy["hook"]),
            "images": images,
        }
    missing = [field for field in FIELDS if not copy.get(field)]
    if missing:
        sys.exit(f"copy.json di {cf} senza {', '.join(missing)}")
    # Il fatto forte, facoltativo: le parole di `what` su cui il reel passa l'evidenziatore.
    copy.setdefault("what_key", "")
    if copy["what_key"] not in copy["what"]:
        sys.exit(f"copy.json di {cf}: what_key «{copy['what_key']}» non è in what")
    known = json.loads((saved / "facts.json").read_text())
    post = {
        "name": known["name"],
        "place": spoken(known["places"]),
        "region": spoken([region_name(region) for region in regions_of(known)]),
        "site": urlsplit(known["site"]).hostname.removeprefix("www."),
        "research": known.get("research", []),
        "photos": known.get("photos", []),
        **copy,
    }
    post["slides"] = slides_of(post)
    post["hook_text"] = _hook_text(post["hook"])
    post["hook_lead"], post["hook_place"], post["hook_glue"], post["hook_tail"] = split_hook(
        post["hook_text"], known["places"]
    )
    if "caption" not in post:
        where = f"📍 {post['place']}\n🔗 {post['site']}"
        # Il profilo comunicato dalla startup vince su quello linkato dal suo sito.
        handle = known.get("instagram") or known.get("instagram_site", {}).get("handle")
        if handle:
            where += f"\n👋 @{handle}"
        blocks = [
            f"{post['hook_text']} {post['emoji']}",
            post["what"],
            "\n".join(post.get("extra", [])),
            where,
            CLOSING,
            HASHTAGS if is_innovative_startup(known) else REPORTED_HASHTAGS,
        ]
        post["caption"] = "\n\n".join(block for block in blocks if block)
    if problems := caption_problems(post["caption"]):
        sys.exit(f"la didascalia di {cf} non va:\n" + "\n".join(problems))
    return post | {"points": known["points"], "region_key": cover_region(known, copy)}


def regions_of(facts: dict) -> list[str]:
    """Le regioni delle Sedi, una volta sola e nell'ordine dei luoghi: una startup può averne in
    più regioni. Senza, quella del Registro."""
    return [region for region in dict.fromkeys(_place_regions(facts).values()) if region]


def cover_region(facts: dict, copy: dict) -> str | None:
    """La sagoma della copertina, dal copy.json com'è scritto: la regione della Sede nella città
    del gancio, se ne nomina una, se no quella del primo luogo. Una spiegazione non ha regione
    (l'Italia). La usano composed e il turno delle copertine (cover.variant_index)."""
    if copy.get("format") == EXPLAINER:
        return None
    place_regions = _place_regions(facts)
    hook_place = split_hook(_hook_text(copy.get("hook", "")), facts["places"])[1].lower()
    hooked = next(
        (region for place, region in place_regions.items() if place.lower() == hook_place), None
    )
    return hooked or next(iter(regions_of(facts)), None)


def _place_regions(facts: dict) -> dict[str, str | None]:
    """La regione della Sede di ogni luogo, nell'ordine dei luoghi; senza, quella del Registro."""
    known = facts.get("place_regions", {})
    return {place: known.get(place) or facts.get("region") for place in facts["places"]}


def split_hook(hook: str, places: list[str]) -> tuple[str, str, str, str]:
    """L'aggancio diviso attorno alla prima città della startup che nomina, che la copertina
    evidenzia: prima, città, la punteggiatura attaccata alla città (che non va a capo da sola),
    dopo. Se non ne nomina nessuna, tutto prima della città."""
    found = [
        match
        for place in places
        if (match := re.search(rf"\b{re.escape(place)}\b", hook, re.IGNORECASE))
    ]
    if not found:
        return hook, "", "", ""
    first = min(found, key=lambda match: match.start())
    glue, tail = re.match(r"(\S*)(.*)", hook[first.end() :], re.DOTALL).groups()
    return hook[: first.start()], first.group(0), glue, tail


def is_innovative_startup(facts: dict) -> bool:
    """Una startup innovativa per legge: nel Registro (non segnalata) e nella sua sezione startup.
    I `facts.json` scritti prima dell'ADR-0016 non hanno `section`: erano tutte startup."""
    return not facts.get("reported") and facts.get("section", "startup") == "startup"
