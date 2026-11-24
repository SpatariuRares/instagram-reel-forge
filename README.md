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

## Claude Code plugin

The repository is also a Claude Code plugin, `instagram-reel-forge`, and its own marketplace. The
plugin and the package share one version (`.claude-plugin/plugin.json` and `pyproject.toml`) and
are released together with one `v*` tag.

| Path | What it holds |
| --- | --- |
| `.claude-plugin/plugin.json` | the plugin manifest |
| `.claude-plugin/marketplace.json` | the marketplace, with this repository as its only plugin |
| `hooks/hooks.json`, `hooks/check-post.sh` | the check hook |
| `skills/`, `agents/` | the plugin's skills and agents |

Install the command and the plugin at the same tag:

```sh
uv tool install git+https://github.com/SpatariuRares/instagram-reel-forge@v0.1.0
claude plugin marketplace add SpatariuRares/instagram-reel-forge@v0.1.0
claude plugin install instagram-reel-forge@instagram-reel-forge
```

`claude --plugin-dir <checkout>` loads the plugin from a local checkout instead, for development.

The plugin calls the `reelforge` on PATH. After a Write or Edit of a post's `copy.json` or
`facts.json`, the hook finds the project's `reelforge.toml` walking up from the edited file (or,
for content kept in another repository, from the session folder) and runs `reelforge check
<post>` only when the file is in a post folder of `folders.content` or `folders.examples`
(`<folder>/<post>/` or `<folder>/<state>/<post>/`, with the state names of `[states]`; examples
get `--esempio`). Broken rules go back to the writer, agents included (exit 2, on stderr);
anything else is silent. Without `reelforge` on PATH the hook says how to install it. The logic is
`reelforge hook-check` (`src/reelforge/hook.py`), which reads the hook payload on stdin.

## Sviluppo

```sh
uv sync
uv run python -m unittest discover -s tests -t .
uv run ruff check . && uv run ruff format --check .
claude plugin validate .   # the plugin manifest and the marketplace, when claude is installed
```

I test non usano rete né HyperFrames. Girano sul progetto di prova di questo repo
(`reelforge.toml` della radice, col brand pack di `tests/fixture/brand/`). Il test del
riferimento confronta i progetti degli esempi con la copia in `tests/riferimento/`: dopo un
cambio voluto del montaggio, `uv run reelforge riferimento` la riscrive, da rileggere nel diff.

Branch e rilasci come Auxio: si lavora da `develop`, su `main` solo i rilasci, ognuno con un tag
`v*` annotato. La CI (`.github/workflows/ci.yml`) gira sulle pull request e a mano.
