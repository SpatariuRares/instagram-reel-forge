// The opener: the bubble rises in, its bars light up one after the other as the message plays,
// then it drops away just before the camera takes over.
blocks['montage-opener'] = (scene) => {
  const at = start(scene);
  const seconds = length(scene);
  const bubble = scene.querySelector('.bubble');
  tl.fromTo(bubble, { opacity: 0, y: 60 }, { opacity: 1, y: 0, duration: 0.3, ease }, at);
  tl.fromTo(scene.querySelector('.brand'), { opacity: 0 }, { opacity: 1, duration: 0.3, ease }, at + 0.1);
  const bars = scene.querySelectorAll('.bar');
  tl.to(bars, { opacity: 1, duration: 0.05, stagger: Math.max(0.01, (seconds - 0.2) / bars.length) }, at + 0.1);
  if (seconds > 0.6) tl.to(scene, { opacity: 0, duration: 0.15, ease: 'power2.in' }, at + seconds - 0.15);
};
