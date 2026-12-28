/* Copy buttons and the catalog's search. Pages read fine without it. */
(function () {
  'use strict';
  var all = function (selector, from) { return Array.prototype.slice.call((from || document).querySelectorAll(selector)); };

  var live = document.createElement('div');
  live.setAttribute('aria-live', 'polite');
  live.className = 'skip';
  document.body.appendChild(live);
  all('.copy').forEach(function (button) {
    var text = button.getAttribute('data-copy');
    button.setAttribute('aria-label', 'Copy: ' + text);
    function say(word) {
      button.textContent = word;
      live.textContent = word + ': ' + text;
      setTimeout(function () { button.textContent = 'Copy'; }, 1400);
    }
    button.addEventListener('click', function () {
      if (!navigator.clipboard) { say('Failed'); return; }
      navigator.clipboard.writeText(text).then(function () { say('Copied'); }, function () { say('Failed'); });
    });
  });

  // A command that is cut off can be scrolled with the keyboard; one that fits adds no tab stop.
  function markWide() {
    all('.ct').map(function (el) { return [el, el.scrollWidth > el.clientWidth]; }).forEach(function (pair) {
      if (pair[1]) pair[0].setAttribute('tabindex', '0'); else pair[0].removeAttribute('tabindex');
    });
  }
  markWide();
  window.addEventListener('resize', markWide);
  if (document.fonts) document.fonts.ready.then(markWide);

  var search = document.getElementById('search');
  if (!search) return;
  var items = all('.items li'), buttons = all('.filters button'), count = document.querySelector('.count'), kind = 'all';
  // An item is found by its text, its kind and the plugin it belongs to.
  var texts = items.map(function (item) {
    return [item.closest('.group').querySelector('h2').textContent, item.getAttribute('data-kind'), item.textContent].join(' ').toLowerCase();
  });
  function apply() {
    var words = search.value.trim().toLowerCase().split(/\s+/), shown = 0;
    items.forEach(function (item, i) {
      item.hidden = !((kind === 'all' || item.getAttribute('data-kind') === kind) &&
        words.every(function (word) { return texts[i].indexOf(word) !== -1; }));
      if (!item.hidden) shown++;
    });
    all('.group').forEach(function (group) { group.hidden = !group.querySelector('li:not([hidden])'); });
    count.textContent = shown ? shown + (shown === 1 ? ' result' : ' results') : 'No matches. Try another word or filter.';
  }
  search.addEventListener('input', apply);
  buttons.forEach(function (button) {
    button.addEventListener('click', function () {
      kind = button.getAttribute('data-filter');
      buttons.forEach(function (other) { other.setAttribute('aria-pressed', String(other === button)); });
      apply();
    });
  });
  apply();
})();
