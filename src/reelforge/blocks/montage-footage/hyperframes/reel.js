// The eased zoom of the image of an insert, from the whole image to its point, shared by the
// panel and the card: it lives with the footage, which every montage has.
const zoomed = (scene, at, seconds) => {
  const scale = parseFloat(scene.dataset.zoom || '1');
  if (scale <= 1) return;
  const image = scene.querySelector('.shot-image');
  const origin = `${parseFloat(scene.dataset.zoomX) * 100}% ${parseFloat(scene.dataset.zoomY) * 100}%`;
  tl.fromTo(
    image,
    { scale: 1, transformOrigin: origin },
    { scale, transformOrigin: origin, duration: Math.max(0.3, Math.min(1.4, seconds * 0.6)), ease: 'power2.inOut' },
    at + Math.min(0.3, seconds * 0.15),
  );
};
