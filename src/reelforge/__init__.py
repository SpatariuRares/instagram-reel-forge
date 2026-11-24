"""I moduli di social/build.py, uno per lavoro (regole in social/README.md).

    config     la configurazione del progetto, reelforge.toml: cartelle, stati, pagina, formati,
               tipi di post
    brand      il brand pack, brand.toml: nome e logo, token, font, suoni, la presentatrice
    brand_texts  i testi del brand pack: hashtag, chiusura, emoji, frasi da evitare, voce, regole
    paths      le cartelle (quelle del progetto da config) e i nomi dei file
    states     gli stati di un post: approve e mark_published spostano, committano e pushano
    environment  le variabili d'ambiente, anche dal .env del checkout principale
    facts      facts.json dalla fonte del tipo di post, col nucleo dei fatti controllato
    content    i testi e i fatti di un post: copy.json composto con facts.json
    texts      le regole sui testi comuni a tutti i blocchi: parole, cifre, fonti, tempo di lettura
    models     i modelli di esempio, «startup» e «spiegazione»: le sequenze di blocchi
    rules      le regole dei modelli (ordine, quante slide, fondi vicini, durata del reel)
    compose    un post nei due formati, dai blocchi: variabili, slide, scene, tempi, suoni
    geo        proiezione, sagome e pin sulla mappa
    cover      le misure della copertina che dipendono dalla startup
    assets     token, font, suoni e musica del brand pack copiati nei progetti
    presenter  la presentatrice delle spiegazioni: pose per ruolo, outfit, ripiego senza
    render     da copy.json ai progetti HyperFrames, poi MP4, JPEG e didascalia; l'anteprima
    reference  il riferimento dei progetti dell'anteprima: confronto col diff e aggiornamento

Il catalogo dei blocchi è il pacchetto accanto, social/blocks/ (una cartella per blocco, con la
sua resa, le sue regole e le sue misure); la pagina di ogni formato sta in social/formats/.
    motion     i tratti fermi e i colpi di un reel, e le soglie sotto cui è lento
    loudness   il volume di un reel dopo la resa: misura EBU R128 e correzione al livello dei social
    promo      i reel promozionali fatti a mano: da social/promo/<nome>/ a out/<nome>/ e la resa
    schedule   calendario e piano di Business Suite
    bucket     la coda sul bucket R2: manifesto e file delle voci, uscite del Worker, token
    queue      cosa mettere in coda per l'API di Instagram, coi controlli (ADR-0013)
    published  il controllo del giorno dopo: cosa è uscito, gli id accanto ai post, la pulizia
    insights   le statistiche dei post usciti (API di Instagram) e la tabella per l'analisi
    studio     il server dello studio in localhost: l'app di studio/, le rese e l'API JSON
    changes    le modifiche al programma dallo studio: anteprima, controlli e scrittura
    repository commit e push dei file cambiati del repo dei contenuti (content/)

Una tantum, con dipendenze in più: maps (in assets/geo/ italy.svg e le regioni, da Natural Earth)
e outfit (le pose della presentatrice da un foglio di ChatGPT).
"""
