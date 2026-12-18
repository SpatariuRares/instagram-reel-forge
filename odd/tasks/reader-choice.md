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
- [ ] T5 S6 Astra acceptance, help, README, skills, agent — inline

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
