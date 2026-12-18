# Reader test: carousel text variants read by the ideal reader before the render

Objective: an optional project flow where agents write N text variants of one carousel, fresh ideal-reader agents read each one per profile, and the engine checks, scores, ranks, zips and keeps the chosen one; the render waits for the author's pick.
Branch: `feat/reader-test` (from `develop`). Delivery: ask-on-risk. Runner: `unset VIRTUAL_ENV && uv run python -m unittest discover -s tests -t .`, `uv run ruff check .`, `uv run ruff format --check .`.

## Specs

- S1 Config: "Rendi configurabili a livello di pagina, con possibilità di modifica per singolo brief, il profilo del lettore, la lingua, il numero di varianti, la griglia, la scala, la soglia e il criterio di confronto. Mostra i valori effettivi prima di avviare gli agenti. Non incorporare nel motore le preferenze di una singola pagina." Plus (L2) named profiles: "una pagina potra essere per AI addicted e curiosi generici o per dev esperti + junior"; the brief picks the profiles; a skill creates a profile file by asking the owner.
- S2 Split: "La preparazione delle varianti e le letture indipendenti spettano agli agenti. Affida al codice i controlli sui dati, il calcolo dei punteggi, la selezione e la conservazione dei risultati."
- S3 Variants: "Verifica le fonti una volta. Genera testi con angoli diversi sullo stesso brief. Varia la situazione iniziale, la spiegazione, la prova o la conclusione. Cambiare soltanto il titolo non basta. Mantieni i vincoli del brief e conserva fuori dal testo i collegamenti tra affermazioni e fonti."
- S4 Pre-read checks: "Controlla prima della lettura i requisiti deterministici del formato e i duplicati esatti. Evita di far votare testi che il motore già sa di non poter usare."
- S5 Isolation: "Passa a ogni lettore solo il profilo, la consegna di lettura e il JSON del suo carosello. Usa contesti isolati, anche se devi eseguire gli agenti in più gruppi. Un agente che ha già letto una variante non può fare da lettore nuovo per la successiva."
- S6 Reader JSON: "Includi tutte le slide in ordine. Conserva anche numeri, unità, etichette e fumetti quando fanno parte del testo visibile. Escludi tag nascosti, caption, URL di ricerca, brief, note dell’autore, immagini, percorsi locali, altre proposte e giudizi precedenti. Fornisci direttamente il JSON, senza accesso al repository o al web."
- S7 Reading prompt: the "Modello di richiesta al lettore" of the brief (story first, then the grid with {{griglia}} and {{scala}}, main doubt and its slide); "Non anticipare il messaggio atteso, il nome di un concetto da ricordare o la soglia."
- S8 Scores: "Fai calcolare la somma al software. Conserva il giudizio testuale e i voti per criterio per variante. Un voto mancante, fuori scala o una lettura fallita lascia la valutazione incompleta. Permetti di riprendere solo le letture mancanti. Non presentare una simulazione come feedback di utenti reali né come previsione dei salvataggi su Instagram."
- S9 Finalists: "Mostra all’autore solo le varianti sopra soglia, ordinate per voto e poi per ID. Per ognuna restituisci gancio, voto, cosa ha capito il lettore, dubbio principale e link al JSON completo. Prepara uno ZIP con i soli finalisti. Se nessuna supera la soglia, riassumi i problemi ricorrenti e fermati prima del render. Non abbassare la soglia." Multi-profile rule (L3): finalist only above the threshold for every profile, ranked by the lowest score, then ID.
- S10 Pick: "Attendi la scelta anche in caso di un unico finalista. Una risposta come «la 04» seleziona quella versione. Conserva gli altri testi salvo richiesta esplicita di eliminarli. In caso di pulizia rimuovi anche gli archivi che contengono le versioni scartate, senza toccare altri post."
- S11 Protection and reuse: "Tieni le alternative separate dal post corrente. Durante la selezione non sovrascrivere una versione approvata, i media esistenti o i dati di pubblicazione." "Collega il giudizio al testo effettivamente letto, al profilo e alla griglia. Se cambia una sola variante, rivaluta solo quella. Un cambio di illustrazione a testo invariato richiede soltanto il controllo grafico. Se cambia il profilo, i voti precedenti non sono confrontabili." "Verifica che il testo visibile coincida con quello selezionato. Se per farlo stare devi cambiare il gancio o aggiungere una spiegazione, mostra la differenza e ripeti la prova su quel testo prima del render." "Tieni distinti selezione del testo, approvazione editoriale e pubblicazione. Conserva il percorso già disponibile per la consegna del singolo formato."
- S12 Graphics: "Se il brand richiede varietà, verifica prima del render che il post usi il numero minimo di composizioni previsto. Usa i layout dichiarati dal brand e i campi della slide in `copy.json`." "Verifica se il controllo di impaginazione può girare già sulla pagina HTML composta, con font e asset caricati, prima di esportare tutte le immagini. [...] Se esiste già un punto di estensione adatto, documentalo con un esempio."
- S13 Acceptance (simulated answers, no model calls): fixture page with "dieci varianti, cinque criteri da 0 a 2 a passi di 0,5 e soglia stretta maggiore di 8"; second profile "con tre varianti, due criteri e una soglia diversa"; every row of the brief's acceptance table; "Progetto senza questa opzione: Il flusso esistente continua a funzionare."
- Assumptions (told to the owner, approved L3): `visual.json` does not exist (images are `image` in copy.json slides); "fumetti" are any visible text field of a slide; brief.md is read by the engine only for its `[reader_test]` header table.

## Tasks

- [ ] T1 S1,S4,S6,S8,S9,S10,S11,S13 engine: `[reader_test]` settings + brief override, `reelforge variants check|record|rank|pick`, reader JSON, readings keyed by text+profile+grid, finalists zip, pick into drafts, chosen-text guard in `check` — inline
- [ ] T2 S12 brand `min_compositions` checked before the render; document the overlap check on `reelforge fill` HTML — inline
- [ ] T3 S2,S3,S5,S7 agents/skills: `agents/ideal-reader.md`, reader-test branch of `prepare-post`, post-writer variants mode, profile-creation skill — inline
- [ ] T4 docs (README, config docstring, CLI help), full suite, example run, report

Route evidence: one parent session; units depend on each other (T3 uses T1's commands); no writer trigger.

## Log

- L1 (2026-12-18, user, pasted brief "ReelForge · Varianti e prova con il follower ideale"): full text in the session transcript; specs S1-S13 quote it verbatim.
- L2 (2026-12-18, user): "voglio che in reel forge ci sia la possibilita di creare il followe ideale in più versioni ad esempio una pagina potra essere per AI addicted e curiosi generici o per dev esperti + junior"
- L3 (2026-12-18, user): "si va bene, procedi" — approves the design (variants under `<renders>/<id>/variants/`, commands check/record/rank/pick, ideal-reader agent, min compositions, overlap check documented) and the multi-profile rule.
