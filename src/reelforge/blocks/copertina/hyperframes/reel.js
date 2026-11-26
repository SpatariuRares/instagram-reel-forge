// Cover: the question of the hook is already on screen (it is the cover), the answer comes in
// one word at a time; then the little hop of the greeting and the sticker.
blocks.copertina = (scene) => {
  const at = start(scene);
  const hookWords = splitWords(document.getElementById('hook-text'));
  const asked = hookWords.findIndex((word) => /[?!.…]$/.test(word.textContent));
  const answer = asked >= 0 ? hookWords.slice(asked + 1) : [];
  tl.fromTo('#hook-text', { scale: 1.08, transformOrigin: 'left center' }, { scale: 1, duration: 0.7, ease }, at);
  tl.fromTo('#cover-art', { scale: 1.04 }, { scale: 1, duration: 0.7, ease }, at);
  tag('#cover-tag', at + 0.15);
  tl.fromTo('#cover-presenter', { y: 24 }, { y: 0, duration: 0.7, ease }, at);
  if (answer.length) {
    tl.set(answer, { opacity: 0 }, at);
    tl.fromTo(answer, { opacity: 0, filter: 'blur(6px)' }, { opacity: 1, filter: 'blur(0px)', duration: 0.2, ease: 'power2.out', stagger: 0.12 }, at + 0.85);
  }
  hop('#cover-presenter', at + 1.4);
  tl.fromTo('#cover-sticker', { scale: 0, rotation: -30 }, { scale: 1, rotation: 10, duration: 0.6, ease: 'back.out(2.2)' }, at + 2.2);
};
