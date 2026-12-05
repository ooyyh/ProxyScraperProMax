/* Theme: light / dark / auto. Loaded early to avoid a flash of wrong theme. */
(function (global) {
  "use strict";

  const STORAGE = "pspm_theme";
  const VALID = ["auto", "light", "dark"];

  function stored() {
    try {
      const v = global.localStorage.getItem(STORAGE);
      return VALID.includes(v) ? v : "auto";
    } catch (e) { return "auto"; }
  }

  function systemPref() {
    return global.matchMedia && global.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }

  function resolve(mode) {
    return mode === "auto" ? systemPref() : mode;
  }

  function apply(mode) {
    const effective = resolve(mode);
    document.documentElement.setAttribute("data-theme", effective);
    document.documentElement.setAttribute("data-theme-mode", mode);
    try { global.localStorage.setItem(STORAGE, mode); } catch (e) { /* ignore */ }
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.setAttribute("aria-label", effective === "light" ? "Switch to dark" : "Switch to light");
      btn.setAttribute("title", effective === "light" ? "Switch to dark" : "Switch to light");
      const sun = btn.querySelector(".icon-sun");
      const moon = btn.querySelector(".icon-moon");
      if (sun && moon) {
        sun.style.display = effective === "light" ? "none" : "block";
        moon.style.display = effective === "light" ? "block" : "none";
      }
    });
    global.dispatchEvent(new CustomEvent("pspm:theme", { detail: { mode, effective } }));
  }

  function cycle() {
    const order = ["auto", "light", "dark"];
    const cur = stored();
    const next = order[(order.indexOf(cur) + 1) % order.length];
    apply(next);
  }

  // Apply immediately (before DOM is ready) to avoid a flash.
  const params = new URLSearchParams(global.location.search);
  const queryTheme = params.get("theme");
  apply(VALID.includes(queryTheme) ? queryTheme : stored());

  if (global.matchMedia) {
    const mq = global.matchMedia("(prefers-color-scheme: light)");
    const onChange = () => { if (stored() === "auto") apply("auto"); };
    if (mq.addEventListener) mq.addEventListener("change", onChange);
    else if (mq.addListener) mq.addListener(onChange);
  }

  global.Theme = {
    apply: apply,
    cycle: cycle,
    get mode() { return stored(); },
    get effective() { return resolve(stored()); }
  };
})(window);
