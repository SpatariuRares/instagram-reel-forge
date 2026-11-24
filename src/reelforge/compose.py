"""Un post nei suoi due formati: le slide del carosello e le scene del reel, ognuna dal suo blocco
del catalogo (reelforge/blocks/), nella pagina del formato (reelforge/formats/), coi testi del
post, i tempi e la numerazione. Quello che è del marchio (logo, nome, font, la presentatrice) lo mette il
brand pack (brand.py)."""

import html
import json
import re
import textwrap
from pathlib import Path

from reelforge.blocks import CATALOG, Block, Fill

from . import brand
from .models import Model
from .paths import FORMATS
from .presenter import staged
from .rules import WIPE

# Tra apici nelle pagine scritte a mano, tra virgolette quando le salva l'app di HyperFrames.
VARIABLES = re.compile(r"""data-composition-variables=(?:'([^']*)'|"([^"]*)")""")
SECTION_START = re.compile(r'(<section\b[^>]*?data-start=")\d+(")')
COUNT = re.compile(r'(class="count">)[^<]*(<)')
ROOT_DURATION = re.compile(r'(id="root"[^>]*?data-duration=")([\d.]+)"')
# L'inizio e la durata della scena, sull'elemento radice del frammento.
TIMES = re.compile(r'data-start="[\d.]+" data-duration="[\d.]+"')
# I suoni di un blocco: nel frammento l'ora è dall'inizio della scena («+1.35»).
AUDIO = re.compile(r"[ \t]*<audio\b[^>]*></audio>\n?")
OFFSET = re.compile(r'((?<![\w-])id="([^"]+)"[^>]*?data-start=")\+([\d.]+)"')
TRACK = re.compile(r'data-track-index="(\d+)"')
CUT = FORMATS / "reel/cut.html"
# Dove vanno i blocchi nella pagina: il loro CSS, le slide o le scene, i loro script.
STYLES, PARTS, SCRIPTS = "      /* blocchi */\n", "      <!-- blocchi -->\n", "      // blocchi\n"
# Dove vanno nella pagina i @font-face e il logo del brand pack, e lo spazio del marchio dei
# blocchi.
FONTS, SYMBOL, HEADER = (
    "      /* font */\n",
    "      <!-- simbolo del marchio -->\n",
    "<!-- marchio -->",
)


def carousel(project: Path, post: dict, slides: list[dict]) -> None:
    """Le slide del carosello nel loro ordine, una al secondo, ognuna col suo numero «n/N»."""
    used = blocks_of(slides)
    fill = Fill("carousel", project, post)
    parts = [CATALOG[slide["kind"]].fill(part(slide, "carousel"), slide, fill) for slide in slides]
    source = assemble("carousel", used, parts)
    (project / "index.html").write_text(number_slides(with_variables(source, used, post)))


def reel(project: Path, post: dict, scenes: list[dict], model: Model) -> float:
    """Le scene del reel una dopo l'altra, ognuna lunga quanto dice il suo blocco, coi suoi suoni
    all'ora giusta e un taglio (tendina e fruscio) all'inizio di ognuna dopo la prima; poi la
    musica e la durata. I suoni vanno in fondo, nell'ordine delle loro tracce. Restituisce la
    durata, per la musica."""
    used = blocks_of(scenes)
    fill = Fill("reel", project, post)
    page = (FORMATS / "reel/index.html").read_text()
    sounds = AUDIO.findall(page)
    page = AUDIO.sub("", page)
    parts, starts, at = [], [], 0
    for scene in scenes:
        block = CATALOG[scene["kind"]]
        seconds = block.seconds(scene, post)
        source = block.fill(part(scene, "reel"), scene, fill)
        source = TIMES.sub(f'data-start="{at:g}" data-duration="{seconds:g}"', source, count=1)
        offsets = block.sounds(seconds)

        def timed(match: re.Match, at: float = at, offsets: dict = offsets) -> str:
            offset = offsets.get(match[2], float(match[3]))
            return f'{match[1]}{round(at + offset, 2):g}"'

        source = OFFSET.sub(timed, source)
        sounds += AUDIO.findall(source)
        parts.append(AUDIO.sub("", source))
        starts.append(at)
        at = round(at + seconds, 2)
    for n, change in enumerate(starts[1:], start=1):
        cut = (
            CUT.read_text()
            .replace('data-start="0"', f'data-start="{round(change - WIPE / 2, 2):g}"')
            .replace('id="whoosh-1"', f'id="whoosh-{n}"')
            .replace("--color-action", "--color-accent" if n % 2 == 0 else "--color-action")
        )
        parts.append(AUDIO.sub("", cut))
        track = f'data-track-index="{model.cut_track(n)}"'
        sounds += [TRACK.sub(track, whoosh) for whoosh in AUDIO.findall(cut)]
    # La musica, la prima della pagina, lunga quanto il reel.
    sounds[0] = TRACK.sub(
        f'data-track-index="{model.music_track}"',
        sounds[0].replace('data-duration="0"', f'data-duration="{at:g}"'),
    )
    sounds.sort(key=lambda sound: int(TRACK.search(sound)[1]))
    source = assemble("reel", used, parts + sounds, page)
    source = ROOT_DURATION.sub(lambda m: f'{m[1]}{at:g}"', with_variables(source, used, post))
    (project / "index.html").write_text(source)
    return at


def blocks_of(slides: list[dict]) -> list[Block]:
    """I blocchi delle slide, una volta ciascuno, nell'ordine in cui compaiono."""
    return [CATALOG[name] for name in dict.fromkeys(slide["kind"] for slide in slides)]


def part(slide: dict, format: str) -> str:
    """Il frammento del blocco della slide, con le pose della presentatrice del brand pack."""
    return staged(CATALOG[slide["kind"]].part(format, "html"), brand.current().presenter)


def assemble(format: str, used: list[Block], parts: list[str], page: str | None = None) -> str:
    """La pagina del formato coi frammenti delle slide al loro posto e, una volta per blocco, il
    suo CSS dentro :where([data-block="…"]) (le sue regole valgono solo nelle sue slide, con la
    loro specificità) e il suo script; poi i font e il logo del brand pack e, in ogni blocco, lo
    spazio del marchio."""
    page = page or (FORMATS / format / "index.html").read_text()
    styles = "".join(
        textwrap.indent(
            f':where([data-block="{block.name}"]) {{\n'
            + textwrap.indent(block.part(format, "css"), "  ")
            + "}\n",
            "      ",
        )
        for block in used
        if block.part(format, "css")
    )
    scripts = "".join(textwrap.indent(block.part(format, "js"), "      ") for block in used)
    shown = "".join(textwrap.indent(source, "      ") for source in parts)
    pack = brand.current()
    return (
        page.replace(STYLES, STYLES + styles, 1)
        .replace(PARTS, PARTS + shown, 1)
        .replace(SCRIPTS, SCRIPTS + scripts, 1)
        .replace(FONTS, textwrap.indent(pack.font_faces, "      "), 1)
        .replace(SYMBOL, textwrap.indent(pack.symbol, "      "), 1)
        .replace(HEADER, pack.header)
    )


def with_variables(source: str, used: list[Block], post: dict) -> str:
    """Le variabili della composizione dei blocchi coi valori del post (quelle che il post non ha,
    le etichette, tengono il valore d'esempio), nell'attributo della pagina e negli elementi che
    le mostrano (data-var-text)."""
    variables = {}
    for block in used:
        for variable in block.variables:
            variables.setdefault(variable["id"], dict(variable))
    for variable in variables.values():
        variable["default"] = value = post.get(variable["id"], variable["default"])
        shown = re.compile(rf'(data-var-text="{re.escape(variable["id"])}"[^>]*>)[^<]*(<)')
        text = html.escape(value, quote=False)
        source = shown.sub(lambda m, text=text: f"{m[1]}{text}{m[2]}", source)
    attribute = html.escape(json.dumps(list(variables.values()), ensure_ascii=False), quote=True)
    return VARIABLES.sub(lambda _: f"data-composition-variables='{attribute}'", source, count=1)


def number_slides(source: str) -> str:
    """Ogni slide al suo secondo, col suo numero «n/N», e la durata totale."""
    total = len(SECTION_START.findall(source))
    starts, numbers = iter(range(total)), iter(range(1, total + 1))
    source = SECTION_START.sub(lambda m: f"{m[1]}{next(starts)}{m[2]}", source)
    source = COUNT.sub(lambda m: f"{m[1]}{next(numbers)}/{total}{m[2]}", source)
    return ROOT_DURATION.sub(lambda m: f'{m[1]}{total}"', source, count=1)
