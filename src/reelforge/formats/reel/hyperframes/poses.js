// The pose changes of the talking presenter (the pose track), only in the reels that have them:
// at each change one pose is shown, with its mouth patches, and the switch pops (a squash that
// springs back), as in Talking Explainer (MIT, (c) 2026 Kenneth Villar).
{
  document.querySelectorAll('.presenter[data-poses]').forEach((presenter) => {
    const poses = [...presenter.querySelectorAll('.pose')];
    const pop = presenter.querySelector('.pop');
    JSON.parse(presenter.dataset.poses).forEach(([at, name]) => {
      poses.forEach((pose) => tl.set(pose, { opacity: pose.dataset.pose === name ? 1 : 0 }, at));
      tl.fromTo(
        pop,
        { scaleX: 1.04, scaleY: 0.95 },
        { scaleX: 1, scaleY: 1, duration: 0.42, ease: 'back.out(2.2)', immediateRender: false },
        at,
      );
    });
  });
}
