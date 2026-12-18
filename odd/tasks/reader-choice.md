# Reader choice: explicit pick below the threshold, several readings, slide cache

Objective: bring into the engine what Spati keeps by hand for Astra (choice.json, extra
readings, per-slide cache). Branch `feat/reader-choice` from develop (v0.11.0). Delivery:
ask-on-risk. Tests: `unset VIRTUAL_ENV && uv run python -m unittest discover -s tests -t .`

## Specs

- S1 Explicit choice below the threshold: "`variants pick <name> <id> --below "<motivo>"` per
  scegliere una variante anche sotto soglia. `choice.json` guadagna un blocco `decision`: chi,
  quando, motivo, punteggi, soglia, finalisti del momento. Un nuovo pick non cancella più le
  scelte precedenti: restano nello storico `variants/choices/NN.json`."
- S2 Several readings of the same revision: "`[reader_test]` (pagina, profilo o brief) con
  `readings = N`, quante letture servono, e `aggregate = "first|mean|median|min"`, come
  combinarle. `variants check` dice quante letture mancano, `rank` usa il punteggio combinato. Un
  parere in più si registra con `record --opinion`: resta visibile nel rank, ma non cambia mai il
  punteggio. I file di lettura di oggi si leggono come prima."
- S3 Revision: "`choice.json` registra anche l'hash di ciò che il lettore vede. `guard` accetta
  sia il formato vecchio sia quello nuovo, e `variants unpick` annulla una scelta."
- S4 Slide cache: "Il render del carosello riusa le immagini delle slide che non sono cambiate:
  la chiave è l'hash della slide più la fingerprint del brand pack. Se cambia una sola slide, si
  rifà solo quella."
- S5 Publication record: "Variante, eventuale scelta sotto soglia e punteggi entrano nel record di
  pubblicazione. Così `analyze` può confrontare i punteggi simulati con le metriche reali."
- S6 Tests and docs: "Test su un progetto temporaneo: Astra 05 scelta con 8, una seconda lettura
  da 8,5 e un post senza test dei lettori. Poi aggiorno help, README, la skill `prepare-post` e
  l'agent `ideal-reader`."
- Assumption A1: with a complete set of readings, `record` without `--opinion` stops instead of
  overwriting (a better score is never had by reading again).

## Tasks

- [x] T1 S2 readings, aggregate, opinions — inline — RED 4 fail+1 error, GREEN 24 OK
- [x] T2 S1 S3 pick --below, decision, history, revision, unpick — inline — RED 5 fail, GREEN 31 OK
- [x] T3 S4 per-slide carousel cache — inline — RED 3 fail, GREEN 43 OK (real HyperFrames check in T5)
- [x] T4 S5 reader test in publication.json and report — inline — RED 2 errors, GREEN record+report OK
- [x] T5 S6 Astra acceptance, help, README, skills, agent — inline — full suite 974 OK (skipped=38)

## Log

- L1 (2026-12-18) Request: "Richiesta da Spati per il manager ReelForge. Lavoro extra di analisi
  tecnica in sola lettura sul motore 0.11.0 … Caso reale Astra: variants rank richiede >8, la 05
  ha 8 e un secondo lettore 8,5 sullo stesso testo. L'autore ha scelto la nuova copertina. Spati
  gestisce localmente choice.json con read e hidden, decisione esplicita, pareri extra fuori da
  readings e cache per slide. … Proponi la minima estensione nativa retrocompatibile …"
- L2 User: "non fare la minima ma la massima" → maximal proposal (S1–S6). User: "sì fallo".
- L3 Route: inline for every task; no writer reason (one behaviour chain, shared reader_test.py).
- L4 T3: the slide key includes the post's top-level drawn fields (template variables of
  hyperframes.py read any post field), so a new hook renders every slide; a new caption none.
  `test_a_deleted_slide_renders_only_the_carousel_again` changed to expect the slide back from
  the cache with no capture (behaviour change, intended). HyperFrames slides() now clears old
  frames before a partial capture.
- L5 T5 acceptance on a temp copy of spAttI (Astra, real HyperFrames): Spati's own choice.json
  (variant/read/hidden/decision) guards as before; record 8.5 on 05 stops, --opinion keeps it,
  rank shows it not counted; pick 05 stops without --below, works with it (choice v2, Spati's
  file in choices/01.json); with readings = 2 + mean, 05 = (8 + 8.5) / 2 = 8.25 is a finalist and
  --below is refused; record writes reader_test; a post without variants (cv-generate) checks.
  Slide cache: a new title on slide 2 captured 1 slide; partial result byte-identical to a full
  fresh render. Measured: prepare 84 s, HyperFrames check 23 s, capture 8 s for 10 stills and
  10 s for 1: the cache saves the capture only, a real gain for animated (MP4) slides alone.
  Full suite first run: 8 failures (old slides() call, a Renderer returning fewer images, the
  `.slides` folder in <renders>/<post>/): cache moved into carousel/.slides, slides() without
  post keeps the old path, fewer images leave slides missing as before. Rerun 974 OK.
- L6 Independent verifier (risk item 3): S1–S6 pass, no blockers. One correction batch for its
  notes: broken choice.json stops `record` with a PublicationError, a broken publication.json
  no longer stops `report`, the history numbers after the highest file, `--below`/`--by` never
  take a flag as value, the slide key includes the engine's code, a Renderer returning fewer
  images caches nothing and takes the carousel whole. Documented: reader_score scale with
  several profiles; readings/aggregate re-rank recorded readings. Not changed: a cache rebuild
  of every slide when another file of the post changes (conservative). Full suite 977 OK.
