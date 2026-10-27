"""I moduli di social/build.py, uno per lavoro (regole in social/README.md).

    paths      le cartelle di social/ e i nomi dei file
    content    i testi e i fatti di un post: facts.json dall'API, copy.json composto
    rules      il catalogo delle slide e le regole che build.py controlla
    compose    i testi nei modelli HTML: variabili, slide, scene, pin
    geo        proiezione, sagome e pin sulla mappa
    cover      le misure della copertina che dipendono dalla startup
    assets     token, font, suoni e musica copiati nei progetti
    presenter  la presentatrice delle spiegazioni
    render     da copy.json ai progetti HyperFrames, poi MP4, JPEG e didascalia
    motion     i tratti fermi e i colpi di un reel, e le soglie sotto cui è lento
    schedule   calendario e piano di Business Suite
    insights   le statistiche dei post usciti (API di Instagram) e la tabella per l'analisi

Una tantum, con dipendenze in più: maps (in assets/geo/ italy.svg e le regioni, da Natural Earth)
e outfit (le pose della presentatrice da un foglio di ChatGPT).
"""
