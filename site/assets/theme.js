/* Runs before the page is drawn, so a picked theme never flashes the other one. */
(function () {
  try {
    var theme = localStorage.getItem('theme');
    if (theme === 'light' || theme === 'dark') document.documentElement.setAttribute('data-theme', theme);
  } catch (e) { /* storage is blocked: the system setting applies */ }
})();
