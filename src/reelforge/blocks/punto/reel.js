// Un punto della spiegazione: tag e titolo, la card con le righe che entrano una alla volta (o la
// lista voce per voce) fino a poco prima del taglio, la presentatrice che salta ogni 2,5 s e la
// card che fa un timbro prima del taglio; la foglia di fondo gira lenta.
blocks.punto = (scene) => {
  const at = start(scene);
  const seconds = length(scene);
  const q = (selector) => scene.querySelector(selector);
  const card = q('.card');
  tag(q('.tag'), at + 0.1);
  slam(q('.title'), at + 0.15);
  const rows = scene.querySelectorAll('.list li');
  if (rows.length) {
    tl.fromTo(card, { opacity: 0, y: 80 }, { opacity: 1, y: 0, duration: 0.5, ease }, at + 0.4);
    const step = Math.min(1.6, Math.max(0.45, (seconds - 1.8) / rows.length));
    tl.fromTo(rows, { opacity: 0, x: -50 }, { opacity: 1, x: 0, duration: 0.45, ease, stagger: step }, at + 0.6);
  } else {
    tl.fromTo(card, { opacity: 0, y: 140, rotation: 5 }, { opacity: 1, y: 0, rotation: -1.5, duration: 0.7, ease: 'back.out(1.4)' }, at + 0.45);
    // Un'illustrazione: il disegno entra con un saltino, poi la sua didascalia, se c'è.
    const drawing = q('.illustration');
    if (drawing) tl.fromTo(drawing, { opacity: 0, scale: 0.85 }, { opacity: 1, scale: 1, duration: 0.5, ease: 'back.out(1.6)' }, at + 0.7);
    const text = drawing ? q('.illustration-caption') : card;
    // Le righe come le dispone il browser: parole con lo stesso offsetTop. Una cifra no.
    if (text && !card.classList.contains('figure-card')) {
      const lines = Object.values(Object.groupBy(splitWords(text), (word) => word.offsetTop));
      const step = Math.min(1.6, Math.max(0.6, (seconds - 1.95) / lines.length));
      lines.forEach((line, n) =>
        tl.fromTo(line, { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.3, ease, stagger: 0.03 }, at + 0.75 + n * step),
      );
    }
  }
  // La presentatrice, se la slide la mostra (`"presenter": false` la toglie).
  const presenter = q('.presenter');
  if (presenter) {
    enter(presenter, at + 0.3);
    for (let t = at + 2.5; t < at + seconds - 0.8; t += 2.5) hop(presenter, t);
  }
  if (seconds >= 4) tl.to(card, { rotation: 1, scale: 1.02, duration: 0.35, ease: 'back.out(3)' }, at + seconds - 1.3);
  tl.fromTo(q('.ghost'), { rotation: 0 }, { rotation: -14, duration: seconds, ease: 'none' }, at);
};
