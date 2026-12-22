// A card over the camera: it pops in, its image zooms like a panel's, and it drops away.
blocks['montage-card'] = (scene) => {
  const at = start(scene);
  const seconds = length(scene);
  const card = scene.querySelector('.shot');
  tl.fromTo(card, { opacity: 0, scale: 0.85, rotation: 3 }, { opacity: 1, scale: 1, rotation: -1, duration: 0.3, ease: 'back.out(1.6)' }, at);
  const tagged = scene.querySelector('.tag');
  if (tagged) tag(tagged, at + 0.1);
  zoomed(scene, at, seconds);
  tl.to(scene, { opacity: 0, duration: 0.12, ease: 'power2.in' }, at + Math.max(0.2, seconds - 0.12));
};
