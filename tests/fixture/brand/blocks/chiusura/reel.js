// Chiusura, con la presentatrice che festeggia e fa un salto.
blocks.chiusura = (scene) => {
  const at = start(scene);
  slam('#end-title', at);
  tl.fromTo('#end-follow', { opacity: 0, y: 60 }, { opacity: 1, y: 0, duration: 0.55, ease }, at + 0.2);
  tl.fromTo('#end-soon', { opacity: 0, y: 60 }, { opacity: 1, y: 0, duration: 0.55, ease }, at + 0.3);
  enter('#end-presenter', at + 0.4);
  hop('#end-presenter', at + 1.7);
  tl.fromTo('#end .ghost', { rotation: 0 }, { rotation: 12, duration: length(scene), ease: 'none' }, at);
};
