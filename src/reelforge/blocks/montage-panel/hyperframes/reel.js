// An insert over the camera: it slides in, the image zooms smoothly towards its point (its
// data-zoom), and it leaves just before the camera comes back.
blocks['montage-panel'] = (scene) => {
  const at = start(scene);
  const seconds = length(scene);
  tl.fromTo(scene, { opacity: 0, y: 80 }, { opacity: 1, y: 0, duration: 0.2, ease }, at);
  const tagged = scene.querySelector('.tag');
  if (tagged) tag(tagged, at + 0.1);
  zoomed(scene, at, seconds);
  tl.to(scene, { opacity: 0, duration: 0.12, ease: 'power2.in' }, at + Math.max(0.2, seconds - 0.12));
};
