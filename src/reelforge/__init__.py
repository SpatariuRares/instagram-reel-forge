"""Il motore dei contenuti Instagram (instagram-reel-forge, #401): da copy.json e facts.json ai
progetti HyperFrames e alle rese, coi blocchi, i modelli e il brand pack del progetto. Il progetto
(il codice suo, il suo brand pack, la sua pubblicazione) ne importa solo l'API pubblica, api.py;
il resto è interno (#410, tests/test_engine.py).

    api        l'API pubblica: la sola porta da cui il progetto entra nel motore
    cli        la riga di comando del motore (`reelforge`, `python -m reelforge`), che il progetto
               allarga
    config     la configurazione del progetto, reelforge.toml: cartelle, stati, pagina, formati,
               tipi di post; letta al primo uso, non all'import
    brand      il brand pack, brand.toml: nome e logo, token, font, suoni, la presentatrice
    brand_texts  i testi del brand pack: hashtag, chiusura, emoji, frasi da evitare, voce, regole
    paths      le cartelle (quelle del progetto da config, al primo uso) e i nomi dei file
    states     gli stati di un post: approve e mark_published spostano, committano e pushano
    repository commit e push dei file cambiati del repo dei contenuti
    facts      facts.json dalla fonte del tipo di post, col nucleo dei fatti controllato
    content    i testi e i fatti di un post: copy.json composto con facts.json
    texts      le regole sui testi comuni a tutti i blocchi: parole, cifre, fonti, tempo di lettura
    models     i modelli: la spiegazione e quelli del brand pack, sequenze di blocchi
    rules      le regole dei modelli (ordine, quante slide, fondi vicini, durata del reel)
    compose    un post nei due formati, dai blocchi: variabili, slide, scene, tempi, suoni
    assets     token, font, suoni e musica del brand pack copiati nei progetti
    presenter  la presentatrice delle spiegazioni: pose per ruolo, outfit, ripiego senza
    render     da copy.json ai progetti HyperFrames, poi MP4, JPEG e didascalia; l'anteprima
    reference  il riferimento dei progetti degli esempi: confronto col diff e aggiornamento
    motion     i tratti fermi e i colpi di un reel, e le soglie sotto cui è lento
    loudness   il volume di un reel dopo la resa: misura EBU R128 e correzione al livello dei social
    images     le immagini del brand pack con Codex: illustrazioni, meme, fogli della presentatrice

Dati del pacchetto: il catalogo dei blocchi, reelforge.blocks (una cartella per blocco, con la sua
resa, le sue regole e le sue misure), a cui si aggiungono i blocchi del brand pack (#407); la
pagina di ogni formato, formats/; un post d'esempio per modello del motore, examples/; il CSS
comune e gli effetti sonori, assets/.

Una tantum, con dipendenze in più (`instagram-reel-forge[outfit]`): outfit (le pose della
presentatrice da un foglio di ChatGPT).
"""
