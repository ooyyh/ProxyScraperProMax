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
    return PSPM.copyText(text);
  }

  function flash(button, text) {
    PSPM.flash(button, text);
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
