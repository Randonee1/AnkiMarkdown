// Runs on either side before the shared _card.js formatter.
(function () {
  const sheet = document.querySelector('.md-sheet');
  if (!sheet) return;
  if (sheet.querySelector('.anki-basic')) {
    sheet.classList.add('basic');
    const answer = sheet.querySelector('.extra');
    if (answer) answer.id = 'answer';
  }
  // Preserve existing cidd/nidd references even in profiles without Link Cards.
  const walk = document.createTreeWalker(sheet, NodeFilter.SHOW_TEXT);
  const refs = [];
  while (walk.nextNode()) {
    const t = walk.currentNode;
    if (/[cn]id[a-z]\d{13}/.test(t.data) && !t.parentElement.closest('a,code,pre,.cloze')) refs.push(t);
  }
  for (const t of refs) {
    const fragment = document.createDocumentFragment();
    let start = 0;
    for (const m of t.data.matchAll(/[cn]id[a-z]\d{13}/g)) {
      const a = document.createElement('a');
      a.href = '#' + m[0];
      a.textContent = m[0];
      fragment.append(t.data.slice(start, m.index), a);
      start = m.index + m[0].length;
    }
    fragment.append(t.data.slice(start));
    t.replaceWith(fragment);
  }
  sheet.addEventListener('click', function (ev) {
    const a = ev.target.closest('a[href^="#"]');
    if (a && /^#[cn]id[a-z]\d{13}$/.test(a.hash) && typeof pycmd === 'function') {
      ev.preventDefault();
      pycmd('md-ref:' + a.hash.slice(1));
    }
  });
  if (window.renderCard) window.renderCard();
  else {
    const script = document.createElement('script');
    script.src = '_card.js';
    document.head.append(script);
  }
})();
