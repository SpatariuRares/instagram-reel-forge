// The blinks of the talking presenter (blinks.py), only in the reels where she blinks: in a
// scene with blinks the eyelid patch shows for the length of each blink.
document.querySelectorAll('.presenter[data-blinks]').forEach((presenter) => {
  const eyelids = presenter.querySelector('.eyelids img');
  const duration = parseFloat(presenter.dataset.blink);
  JSON.parse(presenter.dataset.blinks).forEach((at) => {
    tl.set(eyelids, { opacity: 1 }, at);
    tl.set(eyelids, { opacity: 0 }, at + duration);
  });
});
