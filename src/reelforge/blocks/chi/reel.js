// Chi è: il nome sbatte, la card sale vuota e le righe entrano una alla volta, al ritmo di
// lettura, fino a 1,2 s dalla fine della scena. Il fatto forte (what_key di copy.json) entra con
// l'evidenziatore; a metà la presentatrice cambia posa, a fine lettura la card fa un timbro. Posa
// e timbro hanno tempi fissi: il ritmo non dipende da dove il testo va a capo. La scena dura quanto
// serve a leggerla (chi/__init__.py, WHO).
blocks.chi = (scene) => {
  const S2 = start(scene);
  const WHO = length(scene);
  const S3 = S2 + WHO;
  tag('#s2-tag', S2 + 0.05);
  tl.fromTo('#name-text', { opacity: 0, scale: 1.6, transformOrigin: 'left center' }, { opacity: 1, scale: 1, duration: 0.4, ease: 'power4.out' }, S2 + 0.1);
  tl.fromTo('#what-card', { opacity: 0, y: 140, rotation: 5 }, { opacity: 1, y: 0, rotation: -1.5, duration: 0.7, ease: 'back.out(1.4)' }, S2 + 0.45);
  // Le righe come le dispone il browser: parole con lo stesso offsetTop (la rotazione della card
  // è una trasformazione e non lo cambia).
  const whatWords = splitWords(document.getElementById('what-card'));
  const lines = Object.values(Object.groupBy(whatWords, (word) => word.offsetTop));
  // Le parole del fatto forte, in fila dentro il testo; build.py ha già controllato che ci siano.
  const bare = (text) => text.replace(/[.,;:!?…»«]+$/, '');
  const key = (window.__hyperframes?.getVariables?.() ?? {}).what_key?.split(/\s+/).filter(Boolean) ?? [];
  const from = key.length
    ? whatWords.findIndex((_, n) => key.every((word, k) => bare(whatWords[n + k]?.textContent ?? '') === bare(word)))
    : -1;
  const strong = from >= 0 ? whatWords.slice(from, from + key.length) : [];
  strong.forEach((word) => word.classList.add('key'));
  const step = Math.min(1.6, Math.max(0.8, (WHO - 1.95) / lines.length));
  lines.forEach((line, n) =>
    tl.fromTo(line, { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.3, ease, stagger: 0.03 }, S2 + 0.75 + n * step),
  );
  if (strong.length) {
    const keyLine = lines.findIndex((line) => line.includes(strong[0]));
    tl.fromTo(
      strong,
      { backgroundSize: '0% 100%' },
      { backgroundSize: '100% 100%', duration: 0.45 / strong.length, ease: 'none', stagger: 0.45 / strong.length },
      S2 + 0.75 + keyLine * step + 0.3,
    );
  }
  enter('#s2-presenter', S2 + 0.3);
  // A metà tra la card (S2 + 0,45) e il timbro (S3 - 1,35): uguale a sfx-pose, che scrive build.py.
  repose('s2-presenter', S2 + WHO / 2 - 0.45);
  tl.to('#what-card', { rotation: 1.5, scale: 1.02, duration: 0.35, ease: 'back.out(3)' }, S3 - 1.35);
  tl.fromTo('#s2-ghost', { rotation: 0 }, { rotation: -16, duration: S3 - S2, ease: 'none' }, S2);
};
