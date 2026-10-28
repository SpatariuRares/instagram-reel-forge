// Immagine: titolo e immagine sono già sullo schermo dal primo fotogramma (come prima scena è la
// copertina del reel) e si assestano; poi entra l'etichetta e l'immagine fa un piccolo timbro ogni
// secondo, che tiene vivo il reel senza spostarne le scritte mentre si leggono.
blocks.immagine = (scene) => {
  const at = start(scene);
  const seconds = length(scene);
  const q = (selector) => scene.querySelector(selector);
  const picture = q('.picture');
  tl.fromTo(q('.title'), { scale: 1.08, transformOrigin: 'left center' }, { scale: 1, duration: 0.7, ease }, at);
  tl.fromTo(picture, { scale: 0.96 }, { scale: 1, duration: 0.8, ease }, at);
  if (q('.tag').textContent) tag(q('.tag'), at + 0.15);
  for (let t = at + 1.1; t < at + seconds - 0.6; t += 1)
    tl.to(picture, { scale: 0.985, duration: 0.15, ease: 'power2.out', yoyo: true, repeat: 1 }, t);
};
