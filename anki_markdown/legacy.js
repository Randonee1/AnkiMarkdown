(function () {
  if (window.renderCard) window.renderCard();
  else {
    const script = document.createElement('script');
    script.src = '_card.js';
    document.head.append(script);
  }
})();
