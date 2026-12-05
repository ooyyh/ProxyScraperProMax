/* Shared UI helpers: escaping, flags, dates, copy, flash. */
(function (global) {
  "use strict";

  const nf = new Intl.NumberFormat("en-US");
  const dateFmtCache = {};

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }

  function flag(cc) {
    if (!cc || cc.length !== 2 || cc === "ZZ") return "";
    return String(cc).toUpperCase();
  }

  function ccBadge(cc) {
    if (!cc || cc === "ZZ") return '<span class="cc-badge">--</span>';
    return '<span class="cc-badge">' + esc(String(cc).toUpperCase()) + '</span>';
  }

  function formatDate(value, lang) {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleString(lang === "zh" ? "zh-CN" : undefined, {
      year: "numeric", month: "short", day: "2-digit",
      hour: "2-digit", minute: "2-digit"
    });
  }

  function kindLabel(kind) {
    const key = "type." + (kind || "unknown");
    return global.I18N ? global.I18N.t(key) : kind;
  }

  function protoLabel(proto) {
    return String(proto || "").toUpperCase();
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
    button._flashTimer = setTimeout(() => { button.textContent = original; }, 1600);
  }

  function fmt(n) { return nf.format(Number(n) || 0); }

  /* Global copy delegation for [data-copy], [data-copy-url], [data-copy-target]. */
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-copy], [data-copy-url], [data-copy-target]");
    if (!button) return;
    let value = "";
    if (button.dataset.copy) value = button.dataset.copy;
    else if (button.dataset.copyUrl) value = new URL(button.dataset.copyUrl, location.href).href;
    else if (button.dataset.copyTarget) {
      const target = document.getElementById(button.dataset.copyTarget);
      value = target ? target.textContent.trim() : "";
    }
    if (!value) return;
    const ok = await copyText(value);
    if (button.classList.contains("addr")) {
      button.style.color = ok ? "var(--teal)" : "var(--red)";
      setTimeout(() => { button.style.color = ""; }, 800);
    } else {
      flash(button, ok
        ? (global.I18N ? global.I18N.t("common.copied") : "Copied")
        : (global.I18N ? global.I18N.t("common.failed") : "Failed"));
    }
  });

  global.PSPM = {
    nf: nf,
    fmt: fmt,
    esc: esc,
    flag: flag,
    ccBadge: ccBadge,
    formatDate: formatDate,
    kindLabel: kindLabel,
    protoLabel: protoLabel,
    copyText: copyText,
    flash: flash
  };
})(window);
