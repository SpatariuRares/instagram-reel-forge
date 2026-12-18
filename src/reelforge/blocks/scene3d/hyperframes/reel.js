// 3D scene: the title settles and the tag comes in; the models move by themselves, drawn by the
// runtime of the brand's models (reelforge/three/runtime.mjs) from the time of the reel. Like the
// image block, the scene makes a stamp every second (deeper than the image one: the scene is
// mostly transparent, so a small one changes too few pixels), which keeps the reel alive while the
// models hold a pose (the motion check of the reel, reelforge/motion.py).
blocks.scene3d = (scene) => {
  const at = start(scene);
  const seconds = length(scene);
  const q = (selector) => scene.querySelector(selector);
  const stage = q('.stage3d');
  if (q('.title').textContent) tl.fromTo(q('.title'), { scale: 1.08, transformOrigin: 'left center' }, { scale: 1, duration: 0.7, ease }, at);
  tl.fromTo(stage, { scale: 0.96 }, { scale: 1, duration: 0.8, ease }, at);
  if (q('.tag').textContent) tag(q('.tag'), at + 0.15);
  for (let t = at + 1.1; t < at + seconds - 0.6; t += 1)
    tl.to(stage, { scale: 0.95, duration: 0.15, ease: 'power2.out', yoyo: true, repeat: 1 }, t);
};
