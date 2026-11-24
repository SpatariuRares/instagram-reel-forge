"""L'API pubblica del motore (#410): la sola porta da cui il progetto (per Auxio la pubblicazione,
social/publishing/, il suo codice, social/auxio/, il brand pack e build.py) entra nel motore. Il
resto del pacchetto è interno e può cambiare; tests/test_engine.py fa rispettare il confine nei
due sensi. Importarla non legge niente: la configurazione si legge al primo uso.

La configurazione e le cartelle
    project()            la configurazione di reelforge.toml (Config: cartelle, stati, tipi di
                         post), letta una volta per processo; ConfigError se manca o è sbagliata
    post_folder(nome[, contenuti])  la cartella di un post, in quella del suo stato
    post_folders([contenuti])       le cartelle di tutti i post, di ogni stato
    slug(testo)          il testo come nome di cartella o di file

Il post
    composed(nome[, contenuti[, copy]])  copy.json completato dal suo modello coi fatti, con la
                         didascalia; si ferma col perché se le regole non tornano
    first_scene(copy)    quanto dura la prima scena del reel, in secondi
    cover_ms(secondi)    il momento della copertina del reel, in millisecondi
    EXPLAINER            il `format` di copy.json di una spiegazione
    MAX_SLIDES           le slide al più di un carosello (il limite di Instagram)

Gli stati e il repo dei contenuti
    approve, mark_published  spostano un post allo stato dopo, con commit e push (Move,
                         StateError)
    commit_and_push(repo, file, messaggio[, git])  salva i file cambiati del repo dei contenuti;
                         GIT è il comando del controllo di versione

La resa (i reel promozionali)
    base(progetto)       token, font, marchio e suoni del brand pack in un progetto HyperFrames
    check_hyperframes(progetto, etichetta)  il controllo di HyperFrames
    render_reel(progetto, mp4, etichetta)   il reel in MP4, coi controlli di livello e movimento

Il brand pack
    brand_pack()         il brand pack del progetto (Brand), con la presentatrice
    brand_texts()        i suoi testi (BrandTexts): hashtag, chiusura, emoji, regole in più

I blocchi e i modelli del brand pack (lo stesso contratto di quelli del motore)
    Block, Check, Fill, variable, standard_fill, CATALOG, Model
    caption_problems, slide_themes, by_source, hook_text, hook_size, reading_scene

La riga di comando (cli.py), che il progetto allarga coi comandi suoi
    ready()              legge configurazione e brand pack, o ferma il comando con una riga
    options(argv)        gli argomenti e le cartelle (--esempio, --content=, --out=)
    run(args, contenuti, rese)  un comando del motore; False se non è suo
    checked(nome, contenuti)    `check`: le regole del post, e la riga da stampare
    USAGE                l'elenco dei comandi del motore
"""

from blocks import CATALOG, Block, Check, Fill, standard_fill, variable

from . import brand as _brand
from . import brand_texts as _brand_texts
from .assets import base, hook_size
from .brand import Brand
from .brand_texts import Texts as BrandTexts
from .cli import USAGE, checked, options, ready, run
from .config import Config, ConfigError, project
from .content import composed, first_scene
from .models import EXPLAINER, Model
from .paths import post_folder, post_folders, slug
from .render import check as check_hyperframes
from .render import render_reel
from .repository import GIT, commit_and_push
from .rules import MAX_SLIDES, caption_problems, cover_ms, slide_themes
from .states import Move, StateError, approve, mark_published
from .texts import by_source, hook_text, reading_scene


def brand_pack() -> Brand:
    """Il brand pack del progetto, letto una volta per processo."""
    return _brand.current()


def brand_texts() -> BrandTexts:
    """I testi del brand pack del progetto."""
    return _brand_texts.project()


__all__ = [
    "CATALOG",
    "EXPLAINER",
    "GIT",
    "MAX_SLIDES",
    "USAGE",
    "Block",
    "Brand",
    "BrandTexts",
    "Check",
    "Config",
    "ConfigError",
    "Fill",
    "Model",
    "Move",
    "StateError",
    "approve",
    "base",
    "brand_pack",
    "brand_texts",
    "by_source",
    "caption_problems",
    "check_hyperframes",
    "checked",
    "commit_and_push",
    "composed",
    "cover_ms",
    "first_scene",
    "hook_size",
    "hook_text",
    "mark_published",
    "options",
    "post_folder",
    "post_folders",
    "project",
    "reading_scene",
    "ready",
    "render_reel",
    "run",
    "slide_themes",
    "slug",
    "standard_fill",
    "variable",
]
