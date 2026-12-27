(function () {
  // Keep literal IDs and [...] out of the historical _card.js replacements.
  // Restore before MathJax runs, also when _card.js is still loading.
  const sheet = document.querySelector('.md-sheet');
  const restored = [];
  const walk = document.createTreeWalker(sheet, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const node = walk.currentNode;
    const original = node.data;
    const safe = original.replace(/([cn])idd(?=\d{13})/g, '$1\u2060idd')
      .replace(/\[\.\.\.\]/g, match => node.parentElement.closest('.cloze') ? match : '[\u2060...]');
    if (original === safe) continue;
    node.data = safe;
    restored.push(() => {node.data = original;});
  }
  const finish = () => restored.forEach(fn => fn());
  if (window.renderCard) {
    try { window.renderCard(); } finally { finish(); }
  } else {
    const ready = new Promise(resolve => {
      const script = document.createElement('script');
      script.src = '_card.js';
      script.onload = script.onerror = () => { finish(); resolve(); };
      document.head.append(script);
    });
    if (window.onUpdateHook) onUpdateHook.push(() => ready);
  }
})();
