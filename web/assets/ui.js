/* Shared UI helpers: escaping, flags, dates, copy, flash. */
(function (global) {
  "use strict";

  const nf = new Intl.NumberFormat("en-US");
  const icons = {
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    layers: '<path d="m12 3 10 5-10 5L2 8l10-5Zm-10 9 10 5 10-5M2 16l10 5 10-5"/>',
    code: '<path d="m8 6-6 6 6 6m8-12 6 6-6 6m-3-15-2 18"/>',
    globe: '<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
    home: '<path d="m3 10 9-7 9 7v10H3V10Zm6 10v-7h6v7"/>',
    zap: '<path d="m13 2-9 12h7l-1 8 10-13h-8l1-7Z"/>',
    search: '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
    sliders: '<path d="M4 7h5m4 0h7M4 17h9m4 0h3"/><circle cx="11" cy="7" r="2"/><circle cx="15" cy="17" r="2"/>',
    copy: '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
    download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5"/>',
    link: '<path d="m10 13 4-4m-6 6-1 1a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0m0 4 1-1a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0" transform="translate(2 1)"/>',
    refresh: '<path d="M20 7v5h-5M4 17v-5h5M5 7a8 8 0 0 1 13-2l2 3M4 16l2 3a8 8 0 0 0 13-2"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1"/>',
    moon: '<path d="M21 13A9 9 0 0 1 11 3a7 7 0 0 0 10 10Z"/>',
    github: '<path d="M9 19c-4 1-4-2-6-2m12 5v-4c0-1 0-2-1-3 3 0 6-1 6-5 0-1-1-3-2-3 0-1 0-3-1-4-2 0-3 1-4 1h-2c-1 0-2-1-4-1-1 1-1 3-1 4-1 0-2 2-2 3 0 4 3 5 6 5-1 1-1 2-1 3v4"/>'
  };
  function icon(name) {
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (icons[name] || icons.grid) + '</svg>';
  }
  let toastTimer;
  function toast(message) {
    let el = document.getElementById('toast');
    if (!el) { el = document.createElement('div'); el.id = 'toast'; el.className = 'toast'; el.setAttribute('role', 'status'); el.setAttribute('aria-live', 'polite'); document.body.appendChild(el); }
    clearTimeout(toastTimer);
    el.textContent = message; el.hidden = false;
    toastTimer = setTimeout(() => { el.hidden = true; }, 3200);
  }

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
    return date.toLocaleString(lang === "zh" ? "zh-CN" : "en-US", {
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
    toast(text);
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
    toast(global.I18N ? global.I18N.t(ok ? 'common.copied' : 'work.copyFailed') : ok ? 'Copied' : 'Copy failed');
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
    flash: flash,
    toast: toast,
    icon: icon
  };
  document.querySelectorAll('[data-icon]').forEach(el => { el.innerHTML = icon(el.dataset.icon); });
  document.querySelectorAll('[data-theme-toggle]').forEach(button => button.addEventListener('click', () => Theme.cycle()));
  document.getElementById('lang-toggle')?.addEventListener('click', () => I18N.toggle());
})(window);
