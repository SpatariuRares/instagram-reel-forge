// A caption group: it pops in, and each word lights up from when it is spoken until the next.
blocks['montage-captions'] = (group) => {
  const at = start(group);
  tl.fromTo(group, { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.12, ease }, at);
  const words = [...group.querySelectorAll('.caption-word')];
  words.forEach((word, n) => {
    tl.set(word, { attr: { 'data-on': '1' } }, Math.max(at, parseFloat(word.dataset.at)));
    if (n + 1 < words.length) tl.set(word, { attr: { 'data-on': '0' } }, parseFloat(words[n + 1].dataset.at));
  });
};
