// Handle ordinary cards and local note references on both faces.
(function () {
  const sheet = document.querySelector('.md-sheet');
  if (!sheet) return;
  // A client without the add-on gets native tag text and no bridge calls.
  const fallback = sheet.querySelector(":scope > .tags[data-md-static]");
  const raw = document.querySelector("plaintext.md-tags-raw");
  if (fallback && raw) {
    const label = fallback.firstElementChild;
    label.textContent = raw.textContent.split("\n")[0];
    raw.remove();
    label.style.cursor = "text";
    fallback.style.overflowWrap = "anywhere";
    fallback.addEventListener("click", e => e.stopPropagation());
  }
  if (sheet.querySelector('.anki-basic')) {
    sheet.classList.add('basic');
    const answer = sheet.querySelector('.extra');
    if (answer) answer.id = 'answer';
  }
  // Keep punctuation on the same line as the inline formula before it.
  const formula = /(\\\((?:(?!\\\))[\s\S])*\\\)[，。、；：！？）」』”’》,.;:!?)]+)/;
  const texts = document.createTreeWalker(sheet, NodeFilter.SHOW_TEXT);
  const closed = [];
  while (texts.nextNode()) {
    const t = texts.currentNode;
    if (formula.test(t.data) && !t.parentElement.closest('code,pre')) closed.push(t);
  }
  for (const t of closed) {
    t.replaceWith(...t.data.split(formula).map((part, i) => {
      if (i % 2 === 0) return part;
      const span = document.createElement('span');
      span.style.whiteSpace = 'nowrap';
      span.textContent = part;
      return span;
    }));
  }
})();
