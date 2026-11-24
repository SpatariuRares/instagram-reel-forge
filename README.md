# instagram-reel-forge

Reels first, also carousels and single-image posts.

Il motore dei contenuti Instagram: da `copy.json` (i testi) e `facts.json` (i fatti, con le fonti) ai
progetti [HyperFrames](https://www.npmjs.com/package/hyperframes) di un reel e di un carosello, poi
al reel in MP4, alle slide in JPEG e alla didascalia. Il comando è `reelforge`.

Il motore non sa niente del progetto che lo usa: il marchio, i modelli in più e le cartelle li
dicono il progetto e il suo brand pack. È nato dentro [Auxio](https://github.com/SpatariuRares/auxio),
che lo fissa come dipendenza a un tag.

## I tre livelli

| Livello | Dove | Cosa dice |
| --- | --- | --- |
| **Motore** | questo repo, il pacchetto `reelforge` | blocchi generici, formati (reel e carosello), il modello «spiegazione», le regole dei testi, la composizione, la resa e i controlli |
| **Brand pack** | una cartella del progetto, con `brand.toml` | nome e logo, token CSS e font, effetti e musica, la presentatrice, i testi (hashtag, chiusura, frasi da evitare, voce), i blocchi e i modelli del progetto con i loro esempi, la grafica delle copertine, i campi in più dei fatti |
| **Configurazione** | `reelforge.toml`, alla radice del progetto | dove stanno contenuti, rese, prove, brand pack e riferimento; i nomi delle cartelle degli stati; tipo di pagina e formati; i tipi di post, ognuno col suo modello e la sua fonte dei fatti |

`reelforge` trova `reelforge.toml` risalendo dalla cartella corrente; i percorsi sono relativi a
quel file. Se manca il file o un campo, il comando si ferma con una riga e non scrive niente.

### La configurazione

```toml
[folders]
content = "social/content"      # copy.json e facts.json dei post, una cartella per stato
renders = "social/out"          # progetti HyperFrames e rese, rigenerabili
examples = "social/examples"    # le prove (--esempio), mai coi post veri
brand = "social/assets/brand"   # il brand pack
reference = "social/riferimento"  # facoltativa: la copia dei progetti degli esempi

[states]
drafts = "bozze"
approved = "approvati"
published = "pubblicati"

[page]
type = "educational"
formats = ["reel", "carousel", "image"]

[post_types.spiegazione]        # facoltativi: i tipi di post
model = "spiegazione"
# facts_command = ["python3", "fonte.py"]  # facoltativo: scrive i fatti in JSON su stdout
```

Tutti i campi, coi valori ammessi: `src/reelforge/config.py`.

### Il brand pack

`brand.toml` nella cartella `folders.brand`. Le tabelle obbligatorie sono `[identity]`, `[style]`
(coi due font, `display` e `body`) e `[texts]`; le altre sono facoltative: `[presenter]`,
`[blocks]`, `[models]` (con `examples`, un post d'esempio per modello del brand pack), `[cover]`,
`[facts]`. Un blocco del brand pack ha lo stesso contratto di quelli del motore: una cartella con
`BLOCK` in `__init__.py` e le sue parti (`carousel.html`, `reel.html`, CSS e JS); un modello è un
file Python con `MODEL`. Tutti i campi: `src/reelforge/brand.py` e `src/reelforge/brand_texts.py`.
Un brand pack minimo è quello di prova, in `tests/fixture/brand/`.

## Uso

```sh
uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v0.1.0
reelforge                 # l'elenco dei comandi
reelforge check <post>    # solo le regole su copy.json e facts.json
reelforge fill <post>     # i progetti HyperFrames in <renders>/<post>/
reelforge render <post>   # e poi reel.mp4, post-N.jpg e caption.txt
reelforge sync            # l'anteprima dei modelli dai loro esempi
reelforge riferimento     # riscrive il riferimento dei progetti degli esempi
```

La resa chiede `npx hyperframes`, `ffmpeg` e `ffprobe`. Un progetto che allarga la riga di comando
coi suoi comandi importa solo l'API pubblica, `reelforge.api` (`ready`, `options`, `run`, …): il
resto del pacchetto è interno.

## Sviluppo

```sh
uv sync
uv run python -m unittest discover -s tests -t .
uv run ruff check . && uv run ruff format --check .
```

I test non usano rete né HyperFrames. Girano sul progetto di prova di questo repo
(`reelforge.toml` della radice, col brand pack di `tests/fixture/brand/`). Il test del
riferimento confronta i progetti degli esempi con la copia in `tests/riferimento/`: dopo un
cambio voluto del montaggio, `uv run reelforge riferimento` la riscrive, da rileggere nel diff.

Branch e rilasci come Auxio: si lavora da `develop`, su `main` solo i rilasci, ognuno con un tag
`v*` annotato. La CI (`.github/workflows/ci.yml`) gira sulle pull request e a mano.
