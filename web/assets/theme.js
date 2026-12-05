/* Persisted light / dark theme, with explicit ?theme=auto support. */
(function (global) {
  'use strict';
  const STORAGE = 'pspm_theme';
  const VALID = ['auto', 'light', 'dark'];
  function stored() { try { const value = localStorage.getItem(STORAGE); return VALID.includes(value) ? value : 'light'; } catch { return 'light'; } }
  const systemPref = () => global.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  const resolve = mode => mode === 'auto' ? systemPref() : mode;
  let current = stored();
  const query = new URLSearchParams(location.search).get('theme');
  if (VALID.includes(query)) current = query;
  function apply(mode, persist = true) {
    if (!VALID.includes(mode)) return;
    current = mode;
    const effective = resolve(mode);
    document.documentElement.dataset.theme = effective;
    document.documentElement.dataset.themeMode = mode;
    if (persist) {
      try { localStorage.setItem(STORAGE, mode); } catch { /* unavailable storage */ }
      const url = new URL(location.href);
      if (url.searchParams.has('theme')) { url.searchParams.set('theme', mode); history.replaceState(null, '', url); }
    }
    document.querySelectorAll('[data-theme-toggle]').forEach(button => {
      const title = global.I18N ? I18N.t(effective === 'light' ? 'work.themeDark' : 'work.themeLight') : effective === 'light' ? 'Switch to dark mode' : 'Switch to light mode';
      button.title = title; button.setAttribute('aria-label', title);
    });
    const color = document.querySelector('meta[name="theme-color"]');
    if (color) color.content = effective === 'light' ? '#f6f8fa' : '#101519';
    global.dispatchEvent(new CustomEvent('pspm:theme', { detail: { mode, effective } }));
  }
  function cycle() { apply(resolve(current) === 'light' ? 'dark' : 'light'); }
  apply(current, false);
  document.addEventListener('DOMContentLoaded', () => apply(current, false));
  global.addEventListener('pspm:lang', () => apply(current, false));
  global.matchMedia?.('(prefers-color-scheme: dark)').addEventListener('change', () => { if (current === 'auto') apply('auto', false); });
  global.Theme = { apply, cycle, get mode() { return current; }, get effective() { return resolve(current); } };
})(window);
