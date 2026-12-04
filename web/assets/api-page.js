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
    setTimeout(() => { button.textContent = original; }, 1500);
  }

  function formatDate(value) {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleString(undefined, {
      year: "numeric", month: "short", day: "2-digit",
      hour: "2-digit", minute: "2-digit"
    });
  }

  async function init() {
    const base = baseUrl();
    $("base-url").textContent = base;

    try {
      const response = await fetch("api/v1/meta.json", { cache: "no-store" });
      if (response.ok) {
        const meta = await response.json();
        $("api-updated").textContent = formatDate(meta.generated_at);
        $("footer-updated").textContent = formatDate(meta.generated_at);
      }
    } catch (e) {
      $("footer-updated").textContent = "—";
    }

    document.addEventListener("click", async (event) => {
      const button = event.target.closest("[data-copy-path], [data-copy-target]");
      if (!button) return;
      let value = "";
      if (button.dataset.copyPath) {
        value = absolute(button.dataset.copyPath);
      } else if (button.dataset.copyTarget) {
        const target = document.getElementById(button.dataset.copyTarget);
        value = target ? target.textContent.trim() : "";
      }
      if (!value) return;
      const ok = await copyText(value);
      flash(button, ok ? "Copied" : "Failed");
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
