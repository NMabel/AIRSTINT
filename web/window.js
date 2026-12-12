'use strict';
/* The app window's own buttons (minimize, maximize / restore, close). They only show when the page runs in the app window; the window itself is
   web_window.py, which also makes the title bar the place to drag. */
(() => {
  const api = () => (window.pywebview && window.pywebview.api) || null;
  $('#winctl').addEventListener('click', e => {
    const b = e.target.closest('[data-win]'), a = api();
    if (!b || !a) return;
    if (b.dataset.win === 'min') a.minimize();
    else if (b.dataset.win === 'max') a.toggle_maximize();
    else a.close();
  });
  window.setMaxState = on => document.documentElement.classList.toggle('maxed', !!on);
  window.addEventListener('pywebviewready', () => { const a = api(); if (a) a.is_maximized().then(window.setMaxState); });
  /* a double click on the bar maximizes, as on any window: Windows does it itself where the bar is a drag area */
})();
