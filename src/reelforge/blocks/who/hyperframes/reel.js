// Who: the name slams in, the card rises empty and the lines come in one at a time, at reading
// pace, until 1.2 s from the end of the scene. The key fact (what_key of copy.json) comes in with
// the highlighter; halfway the presenter changes pose, at the end of the reading the card makes a
// stamp. Pose and stamp have fixed times: the pace does not depend on where the text wraps. The
// scene lasts as long as it takes to read it (who/__init__.py, WHO_SECONDS).
blocks.who = (scene) => {
  const S2 = start(scene);
  const WHO = length(scene);
  const S3 = S2 + WHO;
  tag('#s2-tag', S2 + 0.05);
  tl.fromTo('#name-text', { opacity: 0, scale: 1.6, transformOrigin: 'left center' }, { opacity: 1, scale: 1, duration: 0.4, ease: 'power4.out' }, S2 + 0.1);
  tl.fromTo('#what-card', { opacity: 0, y: 140, rotation: 5 }, { opacity: 1, y: 0, rotation: -1.5, duration: 0.7, ease: 'back.out(1.4)' }, S2 + 0.45);
  // The lines as the browser lays them out: words with the same offsetTop (the rotation of the
  // card is a transform and does not change it).
  const whatWords = splitWords(document.getElementById('what-card'));
  const lines = Object.values(Object.groupBy(whatWords, (word) => word.offsetTop));
  // The words of the key fact, in a row inside the text; the brand pack checks they are there.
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
  // Halfway between the card (S2 + 0.45) and the stamp (S3 - 1.35): like sfx-pose, the engine's.
  repose('s2-presenter', S2 + WHO / 2 - 0.45);
  tl.to('#what-card', { rotation: 1.5, scale: 1.02, duration: 0.35, ease: 'back.out(3)' }, S3 - 1.35);
  tl.fromTo('#s2-ghost', { rotation: 0 }, { rotation: -16, duration: S3 - S2, ease: 'none' }, S2);
};
