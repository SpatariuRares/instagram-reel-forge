"""I testi del post nei modelli HTML, dai segnaposto scritti nei commenti (<!-- slide -->,
<!-- kind:… -->, <!-- scene -->, <!-- pin -->…): variabili, slide, scene del reel e pin."""

import html
import json
import re
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from .assets import REEL_SECONDS
from .geo import pins
from .presenter import EXPRESSIONS
from .rules import (
    REEL_END,
    THEME_CLASSES,
    WIPE,
    scene_seconds,
    who_seconds,
)

# Tra apici nei modelli scritti a mano, tra virgolette quando li salva l'app di HyperFrames.
VARIABLES = re.compile(r"""data-composition-variables=(?:'([^']*)'|"([^"]*)")""")
PIN = re.compile(r"<!-- pin -->.*?<!-- /pin -->", re.DOTALL)
POSITION = re.compile(r' style="left: [^"]*"')
PIN_SCALE = re.compile(r"--pin-scale: [0-9.]+")
DENSE_PINS = 50  # oltre, i pin sono solo puntini (.pins--dense)
DENSE_GRID = 0.05  # gradi: la cella in cui i puntini densi si fondono
# Le slide della spiegazione: il blocco del modello, i suoi testi e la numerazione. I posti dei
# testi valgono anche per le slide del post.
SLIDE = re.compile(r"<!-- slide -->.*?<!-- /slide -->", re.DOTALL)
SLOT = re.compile(
    r"<!-- (tag|title|card|value|label|source|text|question|caption) -->(.*?)<!-- /\1 -->",
    re.DOTALL,
)
# Le slide del post (README, «Le slide del post»): un blocco del modello per tipo.
KIND = re.compile(r"<!-- kind:(\w+) -->.*?<!-- /kind -->", re.DOTALL)
SECTION_START = re.compile(r'(<section\b[^>]*?data-start=")\d+(")')
COUNT = re.compile(r'(class="count">)[^<]*(<)')
ROOT_DURATION = re.compile(r'(id="root"[^>]*?data-duration=")(\d+)"')
# Gli sfondi delle slide della spiegazione, a turno.
THEMES = ("slide--light", "slide--ink", "slide--soft")
# Il reel della spiegazione: copertina e chiusura fisse, in mezzo una scena per slide, lunga quanto
# serve a leggerla (rules.scene_seconds). Tra due scene il taglio.
SCENE = re.compile(r"<!-- scene -->.*?<!-- /scene -->", re.DOTALL)
CUT = re.compile(r"<!-- cut -->.*?<!-- /cut -->", re.DOTALL)
TIMES = re.compile(r'data-start="[\d.]+" data-duration="[\d.]+"')
# Il reel di una startup: nel modello il gancio dura TEMPLATE_HOOK, «Chi è» TEMPLATE_WHO e il totale
# REEL_SECONDS. Un testo più corto o più lungo cambia la sua scena e sposta tutto quello che viene
# dopo.
TEMPLATE_HOOK = 4
TEMPLATE_WHO = 6.5
START = re.compile(r'(<section\b[^>]*?data-start=")\d+(")')
COUNT = re.compile(r'(class="count">)[^<]*(<)')
ROOT_DURATION = re.compile(r'(id="root"[^>]*?data-duration=")(\d+)"')
# Gli sfondi delle slide della spiegazione, a turno.
THEMES = ("slide--light", "slide--ink", "slide--soft")
# Il reel della spiegazione: copertina e chiusura fisse, in mezzo una scena per slide, lunga quanto
# serve a leggerla (rules.scene_seconds). Tra due scene il taglio.
SCENE = re.compile(r"<!-- scene -->.*?<!-- /scene -->", re.DOTALL)
CUT = re.compile(r"<!-- cut -->.*?<!-- /cut -->", re.DOTALL)
TIMES = re.compile(r'data-start="[\d.]+" data-duration="[\d.]+"')
# Il reel di una startup: il modello ha il gancio lungo HOOK_SECONDS[1], il massimo, e il totale
# REEL_SECONDS. Un gancio corto accorcia la sua scena e sposta prima tutto quello che viene dopo.
START = re.compile(r'data-start="([\d.]+)"')
HOOK_SCENE = re.compile(r'(id="s1"[^>]*?data-duration=")[\d.]+"')
WHO_SCENE = re.compile(r'(id="s2"[^>]*?data-duration=")[\d.]+"')
POSE_SOUND = re.compile(r'(id="sfx-pose"[^>]*?data-start=")[\d.]+"')
WHOLE = re.compile(r'(id="(?:root|bgm)"[^>]*?data-duration=")[\d.]+"')
# Dove la resa copia le illustrazioni di una spiegazione, dentro il progetto.
ILLUSTRATIONS = "assets/illustrations"


def fill(project: Path, copy: dict, points: list[list[float]]) -> None:
    """I testi della startup nelle variabili e nel testo di riserva, poi i pin delle Sedi."""
    index = project / "index.html"
    source = place_pins(index.read_text(), points)
    match = VARIABLES.search(source)
    variables = json.loads(html.unescape(match[1] if match[1] is not None else match[2]))
    for variable in variables:
        old = variable["default"]
        # Le variabili che copy.json non ha (le etichette) tengono il valore del modello.
        new = copy.get(variable["id"], old)
        variable["default"] = new
        # Il testo dentro gli elementi con data-var-text, uguale al valore di default.
        source = source.replace(f">{old}<", f">{html.escape(new, quote=False)}<")
    attribute = html.escape(json.dumps(variables, ensure_ascii=False), quote=True)
    source = VARIABLES.sub(lambda _: f"data-composition-variables='{attribute}'", source, count=1)
    index.write_text(source)


def fit_reel(project: Path, hook_scene: float, who: str) -> float:
    """Il gancio lungo `hook_scene` secondi (content.first_scene, da cui viene anche la copertina)
    e «Chi è» (nome e cosa fa) lungo il tempo di leggerlo (rules.who_seconds): le due scene, le
    tendine e i suoni che vengono dopo, l'inizio delle scene nello script e la durata.
    Restituisce la durata, per la musica."""
    index = project / "index.html"
    who_scene = who_seconds(who)
    first, second = TEMPLATE_HOOK - hook_scene, TEMPLATE_WHO - who_scene
    # Dopo una scena comincia tutto quello che parte dalla sua tendina in poi.
    after_hook = TEMPLATE_HOOK - WIPE / 2
    after_who = TEMPLATE_HOOK + TEMPLATE_WHO - WIPE / 2

    def moved(at: float) -> float:
        return round(at - first * (at >= after_hook) - second * (at >= after_who), 2)

    source = index.read_text()
    source = START.sub(lambda m: f'data-start="{moved(float(m[1])):g}"', source)
    total = round(REEL_SECONDS - first - second, 2)
    source = HOOK_SCENE.sub(lambda m: f'{m[1]}{hook_scene:g}"', source, count=1)
    source = WHO_SCENE.sub(lambda m: f'{m[1]}{who_scene:g}"', source, count=1)
    source = WHOLE.sub(lambda m: f'{m[1]}{total:g}"', source)
    # La presentatrice cambia posa a metà tra la card e il timbro: il suo suono la segue.
    pose = round(hook_scene + who_scene / 2 - 0.45, 2)
    source = POSE_SOUND.sub(lambda m: f'{m[1]}{pose:g}"', source, count=1)
    source = source.replace(f"const S2 = {TEMPLATE_HOOK};", f"const S2 = {hook_scene:g};")
    index.write_text(source.replace(f"const WHO = {TEMPLATE_WHO};", f"const WHO = {who_scene:g};"))
    return total


def place_pins(source: str, points: list[list[float]]) -> str:
    """Ripete il blocco del pin del modello, uno per Sede; con tante Sedi i pin calano. I modelli
    senza mappa (la spiegazione) restano come sono."""
    match = PIN.search(source)
    if match is None:
        return source
    dense = len(points) > DENSE_PINS
    if dense:
        # A questa scala un puntino copre ~5 km: i punti nella stessa cella disegnano lo stesso
        # puntino, e migliaia di elementi in più non fanno caricare la pagina in tempo.
        points = sorted(
            {
                (round(lon / DENSE_GRID) * DENSE_GRID, round(lat / DENSE_GRID) * DENSE_GRID)
                for lon, lat in points
            }
        )
    block = POSITION.sub("", match.group(0))
    repeated = "".join(
        block.replace('class="pin"', f'class="pin" style="left: {x}; top: {y}"', 1)
        for x, y in pins(points)
    )
    scale = 1 if len(points) <= 3 else max(0.12, (3 / len(points)) ** 0.5)
    source = source[: match.start()] + repeated + source[match.end() :]
    if dense:
        source = source.replace('class="pins"', 'class="pins pins--dense"', 1)
    return PIN_SCALE.sub(f"--pin-scale: {scale:.2f}", source, count=1)


def compose(project: Path, slides: list[dict], photos: list[str]) -> None:
    """Le slide del post nell'ordine di copy.json, dai blocchi del modello: i testi nei loro
    posti, il fondo e la foto, scaricata dai Dati comunicati; poi la numerazione."""
    index = project / "index.html"
    source = index.read_text()
    found = list(KIND.finditer(source))
    blocks = {match[1]: match[0] for match in found}
    composed = []
    for slide in slides:
        shown = dict(slide, caption=slide.get("caption", ""))
        if "source" in slide:
            shown["source"] = urlsplit(slide["source"]).hostname.removeprefix("www.")
        block = SLOT.sub(
            lambda slot, shown=shown: slot_html(slot[1], shown, slot[2]), blocks[slide["kind"]]
        )
        block = re.sub(r"slide--\w+", THEME_CLASSES[slide["theme"]], block, count=1)
        if slide["kind"] == "numero":
            block = block.replace("--figure-size: 420px", f"--figure-size: {figure_size(slide)}px")
        if slide["kind"] == "foto":
            url = photos[slide["photo"] - 1]
            name = f"photo-{slide['photo']}{Path(urlsplit(url).path).suffix}"
            with urllib.request.urlopen(url, timeout=60) as response:
                (project / "assets" / name).write_bytes(response.read())
            block = block.replace("assets/photo-1.jpg", f"assets/{name}")
        composed.append(block)
    source = source[: found[0].start()] + "\n      ".join(composed) + source[found[-1].end() :]
    index.write_text(number_slides(source))


def figure_size(slide: dict) -> int:
    """La cifra della slide «numero» più piccola quanto più è lunga, sempre su una riga."""
    return {1: 460, 2: 460, 3: 420, 4: 340}.get(len(slide["value"]), 270)


def number_slides(source: str) -> str:
    """Ogni slide al suo secondo, col suo numero «n/N», e la durata totale."""
    total = len(SECTION_START.findall(source))
    starts, numbers = iter(range(total)), iter(range(1, total + 1))
    source = SECTION_START.sub(lambda m: f"{m[1]}{next(starts)}{m[2]}", source)
    source = COUNT.sub(lambda m: f"{m[1]}{next(numbers)}/{total}{m[2]}", source)
    return ROOT_DURATION.sub(lambda m: f'{m[1]}{total}"', source, count=1)


def stage_class(n: int, slide: dict) -> str:
    """Card e presentatrice di una slide del carosello: a destra o (slide pari) a sinistra della
    card; un'espressione a mezzo busto sta sotto, tagliata dal bordo."""
    side = " stage--left" if n % 2 else ""
    return f"stage{side}{' stage--bust' if slide['pose'] in EXPRESSIONS else ''}"


def presenter_class(n: int, slide: dict) -> str:
    """La presentatrice di una scena del reel: a destra o (scene pari) a sinistra, intera o a
    mezzo busto."""
    side = " presenter--left" if n % 2 else ""
    return f"presenter{side}{' presenter--bust' if slide['pose'] in EXPRESSIONS else ''}"


def explain(project: Path, slides: list[dict]) -> None:
    """Il blocco della slide del modello ripetuto, uno per slide di copy.json (`tag`, `title` e
    `text`, `items` (coppie di emoji e riga), la cifra `value` con `label` e `source` oppure
    l'illustrazione `image` con la `caption`, e la `pose` della presentatrice), con gli sfondi a
    turno e la presentatrice a destra e a sinistra; poi ogni slide al suo secondo, col suo numero,
    e la durata totale."""
    index = project / "index.html"
    source = index.read_text()
    block = SLIDE.search(source)
    repeated = "".join(
        SLOT.sub(lambda slot, slide=slide: slot_html(slot[1], slide), block[0])
        .replace("slide--light", THEMES[n % len(THEMES)], 1)
        .replace("presenter/spiega.png", f"presenter/{slide['pose']}.png")
        .replace('class="stage"', f'class="{stage_class(n, slide)}"')
        for n, slide in enumerate(slides)
    )
    source = source[: block.start()] + repeated + source[block.end() :]
    index.write_text(number_slides(source))


def explain_reel(project: Path, slides: list[dict], cover: float) -> int:
    """Il reel della spiegazione: dopo la copertina, lunga `cover` secondi (content.first_scene,
    da cui viene anche la copertina della coda, la stessa del modello), la scena del modello
    ripetuta, una per slide di copy.json, coi fondi a turno e la presentatrice a destra e a
    sinistra, ognuna lunga quanto serve a leggerla; poi la chiusura, un taglio tra ogni scena e la
    durata. Restituisce la durata, per la musica."""
    index = project / "index.html"
    source = index.read_text()
    block = SCENE.search(source)
    scenes, starts, at = [], [], cover
    for n, slide in enumerate(slides):
        seconds = scene_seconds(slide)
        scene = (
            SLOT.sub(lambda slot, slide=slide: slot_html(slot[1], slide), block[0])
            .replace("slide--light", THEMES[n % len(THEMES)], 1)
            .replace("presenter/spiega.png", f"presenter/{slide['pose']}.png")
            .replace('class="presenter"', f'class="{presenter_class(n, slide)}"')
        )
        scenes.append(TIMES.sub(f'data-start="{at}" data-duration="{seconds}"', scene, count=1))
        starts.append(at)
        at += seconds
    source = source[: block.start()] + "".join(scenes) + source[block.end() :]
    # Un taglio all'inizio di ogni scena e della chiusura, la tendina a metà sul cambio.
    cut = CUT.search(source)
    cuts = "".join(
        cut[0]
        .replace('data-start="2.75"', f'data-start="{change - WIPE / 2:g}"')
        .replace('id="whoosh-1"', f'id="whoosh-{n}"')
        .replace("--color-action", "--color-accent" if n % 2 == 0 else "--color-action")
        for n, change in enumerate([*starts, at], start=1)
    )
    source = source[: cut.start()] + cuts + source[cut.end() :]
    total = at + REEL_END
    for element, attribute, value in (
        ("end", "data-start", at),
        ("sfx-end", "data-start", at + 0.4),
        ("bgm", "data-duration", total),
        ("root", "data-duration", total),
    ):
        source = re.sub(
            rf'(id="{element}"[^>]*?{attribute}=")[^"]*(")', rf"\g<1>{value:g}\2", source, count=1
        )
    index.write_text(source)
    return total


def slot_html(slot: str, slide: dict, default: str = "") -> str:
    """Il testo di un posto del modello; se la slide non lo scrive (l'etichetta), resta quello
    del modello."""
    if slot != "card":
        return html.escape(str(slide[slot]), quote=False) if slot in slide else default
    if "items" in slide:
        rows = "".join(
            f'<li><span class="bullet">{bullet}</span><span>{html.escape(row, quote=False)}'
            "</span></li>"
            for bullet, row in slide["items"]
        )
        return f'<ul class="card list">{rows}</ul>'
    if "value" in slide:
        source = urlsplit(slide["source"]).hostname.removeprefix("www.")
        return (
            f'<div class="card figure-card"><p class="figure display">'
            f"{html.escape(slide['value'], quote=False)}</p>"
            f'<p class="figure-label">{html.escape(slide["label"], quote=False)}</p>'
            f'<p class="source">Fonte: {source}</p></div>'
        )
    if "image" in slide:
        caption = slide.get("caption")
        return (
            '<figure class="card illustration-card">'
            f'<img class="illustration" src="{ILLUSTRATIONS}/{html.escape(slide["image"])}" alt="">'
            + (
                f'<figcaption class="illustration-caption">{html.escape(caption, quote=False)}'
                "</figcaption>"
                if caption
                else ""
            )
            + "</figure>"
        )
    return f'<p class="card">{html.escape(slide["text"], quote=False)}</p>'
