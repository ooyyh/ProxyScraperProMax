/* API reference page: fill base URL, copy endpoints, show build time. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  function baseUrl() {
    return location.origin + location.pathname.replace(/[^/]*$/, "");
  }

  function absolute(path) {
    return baseUrl().replace(/\/$/, "") + "/" + String(path).replace(/^\//, "");
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (e) {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
      document.body.removeChild(area);
      return ok;
    }
  }

  function flash(button, text) {
    if (!button) return;
    const original = button.dataset.original || button.textContent;
    button.dataset.original = original;
    button.textContent = text;
    clearTimeout(button._flashTimer);
    button._flashTimer = setTimeout(() => { button.textContent = original; }, 1500);
  }

  async function init() {
    if (window.I18N) window.I18N.apply();
    const base = baseUrl();
    $("base-url").textContent = base;

    try {
      const response = await fetch("api/v1/meta.json", { cache: "no-store" });
      if (response.ok) {
        const meta = await response.json();
        const when = PSPM.formatDate(meta.generated_at, window.I18N ? window.I18N.lang : "en");
        $("api-updated").textContent = when;
        $("footer-updated").textContent = when;
      }
    } catch (e) {
      $("footer-updated").textContent = "—";
    }

    // Endpoint copy buttons (absolute URLs).
    document.addEventListener("click", async (event) => {
      const button = event.target.closest("[data-copy-path]");
      if (!button) return;
      const value = absolute(button.dataset.copyPath);
      const ok = await copyText(value);
      flash(button, ok ? (window.I18N ? window.I18N.t("common.copied") : "Copied")
                       : (window.I18N ? window.I18N.t("common.failed") : "Failed"));
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
