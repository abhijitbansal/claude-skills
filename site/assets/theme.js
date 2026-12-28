/* Runs before the page is drawn, so a picked theme never flashes the other one. */
(function () {
  function apply() {
    var theme = null;
    try { theme = localStorage.getItem('theme'); } catch (e) { return; /* storage is blocked: the system setting applies */ }
    if (theme === 'light' || theme === 'dark') document.documentElement.setAttribute('data-theme', theme);
    else document.documentElement.removeAttribute('data-theme');
  }
  apply();
  // The theme may have changed on another page: in another tab, or before the visitor came Back to this one.
  window.addEventListener('storage', apply);
  window.addEventListener('pageshow', function (event) { if (event.persisted) apply(); });
})();
