# Post formats, local record, delivery, assets and sources

Objective: native ReelForge commands that replace the Spati local scripts (`scripts/spati.py`, `scripts/spati_art.py`).
Branch: `feat/post-formats-record-delivery` (from `develop`, worktree `../instagram-reel-forge-spati`). Delivery: ask-on-risk. Runner: `uv run python -m unittest discover -s tests -t .`, `uv run ruff check .`, `uv run ruff format --check .`.

## Specs

- S1 "Usa un’unica regola per determinare i formati del post in check, fill, render e handoff. Se il campo manca, eredita i formati della pagina. Se è presente, valida la lista e segnala valori sconosciuti, duplicati o una lista vuota. Mantieni disponibile il render esplicito di un singolo formato." Cases:
  - "Solo carosello, 9 slide su 9 e caption" → "`formats=["carousel"]`, `ready=true`, `missing=[]`. Nessun reel generato automaticamente"
  - "Manca la slide 5 e c’è una vecchia slide 10" → "`ready=false`. Indica la slide mancante anche se ci sono 9 file"
  - "Manca la caption" → "`ready=false`. Segnala la caption"
  - "Solo reel, video e caption presenti" → "Pronto anche senza carosello"
  - "Campo assente, pagina con entrambi i formati, manca il reel" → "Mantieni il comportamento precedente e segnala il reel mancante"
  - "Tieni distinti lo stato editoriale e la disponibilità dei file. Un post pubblicato resta pubblicato anche quando mancano file locali."
- S2 `reelforge record POST_ID --url https://www.instagram.com/p/EXAMPLE/ --date 2026-12-16` (syntax adapted to the CLI): "registrare il permalink, la data, l’account e i formati effettivi". "Valida i dati prima dello spostamento. Conserva tutti i file del post, inclusi loghi e configurazione grafica." "Sposta la bozza in `content/published/POST_ID/` e salva `publication.json`. Esponi il permalink in handoff." "Ripetere la stessa operazione deve lasciare una sola registrazione. In caso di conflitto conserva i dati originali e restituisci un errore chiaro." "Verifica con un test che il comando funzioni senza rete e senza commit, push o pubblicazione su Instagram."
- S3 "Per un carosello genera una cartella ordinata di slide, la caption, un’anteprima unica e uno ZIP. Restituisci in JSON percorsi assoluti a file realmente esistenti. Mostra nella CLI il percorso dell’anteprima e dello ZIP. Verifica ordine, numero e dimensioni delle slide rispetto al template prima di dichiarare la consegna pronta." "Se contenuti, template, asset e versione del motore sono invariati e i file sono integri, riusa il render. Prova anche a cambiare un logo e a eliminare una slide. Entrambi i casi devono invalidare i risultati interessati. Prevedi un’opzione per forzare la rigenerazione."
- S4 "Permetti al brand di dichiarare gli asset richiesti dal template. Se manca un logo obbligatorio, indica slide e file prima del render. Lascia al brand la scelta di font, colori e loghi. Evita regole specifiche di Spati nel motore." "Distingui i riferimenti usati solo come ispirazione dalle fonti citabili. Come prova, aggiungi un video di ispirazione e una fonte pubblica. Verifica che il video, il suo autore e il suo URL non vengano inseriti automaticamente nella caption o nei crediti."
- S0 (all) "con test e un esempio nella guida della CLI. Mantieni compatibili i progetti esistenti. Usa dati di prova in una cartella temporanea. Lascia intatti il progetto Spati e il post pubblicato. Evita pubblicazioni, push e chiamate a Instagram."

## Tasks

- [x] T1 S1,S0 post formats rule + per-slide readiness — inline — cfd5c8b
- [x] T2 S2,S0 `record` command + `publication` in handoff — inline — 794151d
- [x] T3 S4,S0 brand required assets + post slide assets + inspiration vs research — inline — e818e01
- [x] T4 S3,S0 `deliver` command (folder, preview, zip, cache, --force) — inline — 5d12142
- [x] T5 docs/CLI help (with each task), full suite, report

Route evidence: one parent session, units depend on T1 (formats rule) and T3 feeds T4 fingerprint; no writer trigger (not parallel-independent, context fine).

## Log

- L1 (2026-12-16) user request: pasted "ReelForge — richieste per Claude Code dal progetto Spati" (sections 1–4, local read-only references in /Users/raresspatariu/dev/spAttI/).
- L2 baseline on feat/content-manager: 908 tests OK. ReelForge 0.5.0 covers none of S1–S4: handoff/render/fill use only page.formats; no record (mark-published commits and pushes); no delivery; no asset declaration; no inspiration/research split.
- L3 RED observed before each task (test_post_formats 24 failures, test_record 15, test_assets_sources 15; test_delivery written with the command). GREEN per task; full suite 886 OK (38 skipped: web extra not installed in the worktree); ruff check/format clean.
- L4 Decisions: post formats in `post_formats.py`; handoff adds `formats`, `problems`, `publication` (additive); `record` adds optional `page.account`; `[[assets.required]]` in brand.toml + per-post `assets.json`; `facts.json` `inspiration` never cited; `deliver` preview is a self-contained HTML page (engine stays stdlib-only, no ffmpeg/Pillow for the contact sheet).
- L5 Differential check (base develop vs branch, scratch project): check, fill, approve, handoff --approved identical; handoff differs only by the added fields and lines.
- L6 RDD on (default). Assess develop..HEAD committed-only: risk medium, review_due false (under_budget). Risk: none (requested contract additions; stricter carousel readiness is requested by S1).
- L7 Engram mirror pending: mem_save refused by the auto mode classifier (a hook rewrites the call).
