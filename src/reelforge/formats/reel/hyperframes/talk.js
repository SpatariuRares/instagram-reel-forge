// The talking presenter (the presenter track), only in the reels that have one: in a scene with
// a track the mouth patches follow the visemes of the voice, one visible at a time (none on
// `rest`, the pose's own mouth), and the pose bobs with the voice in place of the hop.
{
  const bobY = -9;
  const squash = 0.016;
  document.querySelectorAll('.presenter[data-talking]').forEach((presenter) => {
    const mouths = [...presenter.querySelectorAll('.mouths img')];
    JSON.parse(presenter.dataset.visemes).forEach(([at, viseme]) =>
      mouths.forEach((mouth) => tl.set(mouth, { opacity: mouth.dataset.viseme === viseme ? 1 : 0 }, at)),
    );
    const talk = presenter.querySelector('.talk');
    const frame = parseFloat(presenter.dataset.frame);
    let before = 0;
    JSON.parse(presenter.dataset.bob).forEach(([at, level]) => {
      if (before || level) {
        tl.fromTo(
          talk,
          { y: bobY * before, scaleY: 1 + squash * before },
          { y: bobY * level, scaleY: 1 + squash * level, duration: frame, ease: 'sine.inOut', immediateRender: false },
          at,
        );
      }
      before = level;
    });
  });
}
