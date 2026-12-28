/* Theme switch, copy buttons, late video and the catalog's search. Pages read fine without it. */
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

  // The switch offers the theme that is not showing.
  var root = document.documentElement, night = window.matchMedia('(prefers-color-scheme: dark)');
  var toggle = document.querySelector('.theme');
  function other() {
    var theme = root.getAttribute('data-theme') || (night.matches ? 'dark' : 'light');
    return theme === 'dark' ? 'light' : 'dark';
  }
  function label() { toggle.setAttribute('aria-label', 'Switch to the ' + other() + ' theme'); }
  if (toggle) {
    toggle.hidden = false;
    label();
    night.addEventListener('change', label);
    toggle.addEventListener('click', function () {
      var theme = other();
      // Picking what the system already uses means following the system again.
      var system = theme === (night.matches ? 'dark' : 'light');
      if (system) root.removeAttribute('data-theme'); else root.setAttribute('data-theme', theme);
      try {
        if (system) localStorage.removeItem('theme'); else localStorage.setItem('theme', theme);
      } catch (e) { /* it lasts for this page only */ }
      label();
    });
    new MutationObserver(label).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  }

  // A video loads, and plays silently, only once it is on screen.
  var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  all('video[data-src]').forEach(function (video) {
    var resume = !still;
    video.hidden = false;
    new IntersectionObserver(function (entries) {
      var seen = entries[entries.length - 1].isIntersecting;
      if (seen && !video.src) {
        video.poster = video.getAttribute('data-poster');
        video.src = video.getAttribute('data-src');
      }
      if (seen && resume) {
        video.play().catch(function () { /* autoplay is blocked: the controls remain */ });
      } else if (!seen && video.src) {
        resume = !video.paused;   // one the visitor paused stays paused
        video.pause();
      }
    }, { threshold: 0.25 }).observe(video);
  });

  var search = document.getElementById('search');
  if (!search) return;
  search.parentNode.hidden = false;
  function plain(text) { return text.toLowerCase().replace(/[\u2018\u2019]/g, "'"); }
  var items = all('.skills li'), buttons = all('.filters button'), count = document.querySelector('.count'), kind = 'all';
  // An item is found by its text, its kind, its plugin and its own description, which names the error messages.
  var texts = items.map(function (item) {
    return plain([item.closest('.group').querySelector('h2').textContent, item.getAttribute('data-kind'), item.textContent,
      item.getAttribute('data-search')].join(' '));
  });
  function apply() {
    var words = plain(search.value.trim()).split(/\s+/), shown = 0;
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
