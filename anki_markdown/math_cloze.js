(function () {
  const sheet = document.querySelector('.md-sheet');
  if (!sheet) return;
  const question = sheet.dataset.side !== 'back';
  // Portable templates don't load the historical media script. Expand only
  // native unhinted whole-formula masks before the reviewer's TeX pass.
  if (question) {
    for (const el of sheet.querySelectorAll('.text .cloze[data-cloze]:not(.mask)')) {
      if (el.textContent.trim() !== '[...]' || !/\\(?:\(|\[)/.test(el.dataset.cloze)) continue;
      el.classList.add('mask', 'md-mask');
      el.innerHTML = el.dataset.cloze;
    }
  }
  const sample = document.createElement('span');
  sample.className = 'cloze';
  sheet.append(sample);
  sheet.style.setProperty('--md-weight', getComputedStyle(sample).fontWeight);
  sample.remove();
  function show() {
    for (const box of sheet.querySelectorAll('.md-tex[data-hints]')) {
      const labels = JSON.parse(box.dataset.hints);
      const math = box.querySelector('mjx-math');
      const parts = labels.map((_, i) => math?.querySelector('.md-gap-' + i));
      if (!math || box.querySelector('mjx-merror,merror,[data-mjx-error]') ||
          parts.some(part => !part)) {
        // In particular, don't expose a question on unsupported TeX syntax.
        box.textContent = '——';
        box.dataset.invalid = '1';
      } else {
        parts.forEach((part, i) => {
          if (!labels[i]) return;
          // Reserve the larger box on both sides. Keep the answer and its
          // underline centered at the natural width, even for a long hint.
          const rect = part.getBoundingClientRect();
          const em = parseFloat(getComputedStyle(part).fontSize);
          part.style.setProperty('--md-answer-width', rect.width / em + 'em');
          part.style.setProperty('--md-answer-height', rect.height / em + 'em');
          part.dataset.label = '[' + labels[i] + ']';
        });
        if (question) box.querySelector('mjx-assistive-mml')?.remove();
      }
      box.style.removeProperty('opacity');
    }
    for (const el of sheet.querySelectorAll('.text .cloze')) {
      if (question && !el.classList.contains('mask')) continue;
      const boxes = el.querySelectorAll('mjx-math');
      if (!boxes.length) continue;
      const alone = [...el.childNodes].every(n =>
        n.nodeName === 'MJX-CONTAINER' || !n.textContent.trim());
      if (alone) el.classList.add('md-only-math');
      for (const math of boxes) {
        if (alone || math.closest('mjx-container[display]')) math.classList.add('md-whole');
        if (question) math.parentElement.querySelector('mjx-assistive-mml')?.remove();
      }
    }
    sheet.fit?.();
  }
  if (window.onShownHook) onShownHook.push(show);
})();
