/* Dashboard: stats, combination builder, live explorer, country grid, pool card. */
(function () {
  "use strict";

  const cfg = window.PSPM_CONFIG || {};
  const POOLS = Number(cfg.pools) || 16;
  const $ = (id) => document.getElementById(id);
  const t = (key, vars) => (window.I18N ? window.I18N.t(key, vars) : key);
  const esc = PSPM.esc;
  const fmt = PSPM.fmt;
  const ccBadge = PSPM.ccBadge;

  const state = {
    all: [],
    meta: {},
    catalog: {},
    countries: [],
    // builder selection
    build: { protocol: "", country: "", kind: "", anonymity: "", speed: "" },
    // explorer state
    filtered: [],
    page: 0,
    pageSize: 50,
    search: "",
    sortKey: "speed_ms",
    sortDir: 1
  };

  async function fetchJSON(url) {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(url + " " + response.status);
    return response.json();
  }

  /* ------------------------------------------------------------------ */
  /* Stats                                                              */
  /* ------------------------------------------------------------------ */

  function pct(value, total) {
    if (!total) return "0%";
    return Math.round((Number(value || 0) / Number(total)) * 100) + "%";
  }

  function renderStats() {
    const meta = state.meta || {};
    const byKind = meta.by_kind || {};
    const byProto = meta.by_protocol || {};
    const bySpeed = meta.by_speed || {};

    $("stat-total").textContent = fmt(meta.total || 0);
    $("stat-total-sub").textContent = fmt(meta.unique_ips || 0) + " " + t("common.uniqueIps");
    $("stat-residential").textContent = fmt(byKind.residential || 0);
    $("stat-residential-sub").textContent = pct(byKind.residential, meta.total) + " · " + t("common.home");
    $("stat-datacenter").textContent = fmt(byKind.datacenter || 0);
    $("stat-datacenter-sub").textContent = pct(byKind.datacenter, meta.total) + " · " + t("common.hosting");
    $("stat-mobile").textContent = fmt(byKind.mobile || 0);
    $("stat-mobile-sub").textContent = pct(byKind.mobile, meta.total) + " · " + t("common.cellular");
    $("stat-countries").textContent = fmt(meta.countries || 0);
    $("stat-countries-sub").textContent = t("common.geo");
    $("stat-fast").textContent = fmt(bySpeed.fast || 0);
    $("stat-fast-sub").textContent = fmt(bySpeed.medium || 0) + " " + t("speed.medium").toLowerCase();

    const src = meta.sources || {};
    $("stat-sources").textContent = fmt(src.total || 0);
    $("stat-sources-sub").textContent = fmt(src.ok || 0) + " ok · " + fmt(src.parsed || 0) + " " + t("common.parsed");

    $("hero-total").textContent = fmt(meta.total || 0);
    $("hero-countries").textContent = fmt(meta.countries || 0);

    const when = meta.generated_at || cfg.generatedAt;
    $("updated-at").textContent = PSPM.formatDate(when, window.I18N ? window.I18N.lang : "en");
    $("footer-updated").textContent = PSPM.formatDate(when, window.I18N ? window.I18N.lang : "en");

    const totalEl = $("stat-total");
    if (totalEl) {
      totalEl.title = ["http", "https", "socks4", "socks5"]
        .map((p) => p.toUpperCase() + " " + fmt(byProto[p] || 0)).join(" · ");
    }
  }

  /* ------------------------------------------------------------------ */
  /* Selects (shared)                                                   */
  /* ------------------------------------------------------------------ */

  function fillSelect(select, items, allLabelKey) {
    const current = select.value;
    select.innerHTML = "";
    const all = document.createElement("option");
    all.value = "";
    all.textContent = t(allLabelKey);
    select.appendChild(all);
    items.forEach((item) => {
      const opt = document.createElement("option");
      opt.value = item.value;
      opt.textContent = item.label;
      select.appendChild(opt);
    });
    if ([...select.options].some((o) => o.value === current)) select.value = current;
  }

  function buildSelectOptions() {
    const catalog = state.catalog || {};

    // Country list — sorted by count, already from catalog
    const countryItems = (catalog.countries || [])
      .filter((c) => c.code !== "ZZ")
      .map((c) => ({ value: c.code, label: (c.code || "") + " · " + (c.name || c.code) + " (" + fmt(c.total) + ")" }));

    fillSelect($("build-country"), countryItems, "country.all");

    const protoItems = (catalog.protocols || []).map((p) => ({
      value: p.key, label: p.key.toUpperCase() + " (" + fmt(p.count) + ")"
    }));
    fillSelect($("build-protocol"), protoItems, "common.all");

    const kindItems = (catalog.kinds || []).map((k) => ({
      value: k.key, label: t("type." + k.key) + " (" + fmt(k.count) + ")"
    }));
    fillSelect($("build-kind"), kindItems, "type.all");

    const anonItems = (catalog.anonymity || []).map((a) => ({
      value: a.key, label: a.key.charAt(0).toUpperCase() + a.key.slice(1) + " (" + fmt(a.count) + ")"
    }));
    fillSelect($("build-anonymity"), anonItems, "anonymity.all");

    const speedItems = (catalog.speeds || []).filter((s) => s.key !== "unknown").map((s) => ({
      value: s.key, label: t("speed." + s.key) + " (" + fmt(s.count) + ")"
    }));
    fillSelect($("build-speed"), speedItems, "speed.all");
  }

  /* ------------------------------------------------------------------ */
  /* Builder                                                            */
  /* ------------------------------------------------------------------ */

  function buildFiltered() {
    const b = state.build;
    const query = state.search.trim().toLowerCase();
    return state.all.filter((p) => {
      if (b.protocol) {
        if (b.protocol === "https") { if (!(p.https_capable || p.protocol === "https")) return false; }
        else if (p.protocol !== b.protocol) return false;
      }
      if (b.country && (p.country_code || "ZZ") !== b.country) return false;
      if (b.kind && p.kind !== b.kind) return false;
      if (b.anonymity && (p.anonymity || "unknown") !== b.anonymity) return false;
      if (b.speed && (p.speed_tier || "unknown") !== b.speed) return false;
      if (query) {
        const haystack = [
          p.address, p.country, p.country_code, p.isp, p.org, p.asname, p.asn,
          p.city, (p.sources || []).join(" ")
        ].join(" ").toLowerCase();
        if (!haystack.includes(query)) return false;
      }
      return true;
    });
  }

  // Returns the canonical direct file path for the current selection, or "".
  function directPath() {
    const b = state.build;
    const extra = b.anonymity || b.speed;
    if (extra) return ""; // no static file combines anonymity/speed with the rest
    const parts = [];
    if (b.country) {
      if (b.protocol && b.kind) return "api/v1/country/" + b.country + "/" + b.protocol + "/" + b.kind + ".txt";
      if (b.protocol) return "api/v1/country/" + b.country + "/" + b.protocol + ".txt";
      if (b.kind) return "api/v1/country/" + b.country + "/" + b.kind + ".txt";
      return "api/v1/country/" + b.country + ".txt";
    }
    if (b.protocol && b.kind) return "api/v1/type/" + b.kind + "/" + b.protocol + ".txt";
    if (b.kind) return "api/v1/type/" + b.kind + ".txt";
    if (b.protocol) return "api/v1/" + b.protocol + ".txt";
    return "api/v1/all.txt";
  }

  function directJsonPath() {
    const b = state.build;
    const extra = b.anonymity || b.speed;
    if (extra) return "";
    if (b.country) {
      if (b.protocol && b.kind) return ""; // only txt exists at the deep combo level
      return "";
    }
    if (b.kind && b.protocol) return "api/v1/type/" + b.kind + "/" + b.protocol + ".json";
    if (b.kind) return "api/v1/type/" + b.kind + ".json";
    return "";
  }

  function selectionLabel() {
    const b = state.build;
    const bits = [];
    if (b.protocol) bits.push(b.protocol.toUpperCase());
    if (b.country) bits.push(b.country);
    if (b.kind) bits.push(t("type." + b.kind));
    if (b.anonymity) bits.push(b.anonymity);
    if (b.speed) bits.push(t("speed." + b.speed));
    return bits.join(" · ");
  }

  function renderBuilder() {
    const rows = buildFiltered();
    const total = state.all.length;
    $("builder-count").textContent = fmt(rows.length);
    $("builder-total").textContent = t("builder.of") + " " + fmt(total) + " " + t("common.proxies");
    $("builder-selection").textContent = selectionLabel() || t("common.all");

    const path = directPath();
    const link = $("builder-link");
    const tag = $("builder-tag");
    const openTxt = $("builder-open-txt");
    const openJson = $("builder-open-json");
    const jsonPath = directJsonPath();

    if (rows.length === 0) {
      link.textContent = "—";
      tag.className = "builder-tag filtered";
      tag.textContent = t("builder.empty");
      openTxt.setAttribute("aria-disabled", "true");
      openTxt.href = "#";
      openJson.hidden = true;
      $("builder-hint").textContent = "";
      return;
    }

    link.textContent = path;
    openTxt.href = path;
    openTxt.textContent = t("builder.openList");

    if (jsonPath) {
      openJson.hidden = false;
      openJson.href = jsonPath;
      openJson.textContent = t("builder.openJson");
    } else {
      openJson.hidden = true;
    }

    // Is this combination exactly represented by a static file?
    const b = state.build;
    const exact = !(b.anonymity || b.speed);
    if (exact) {
      tag.className = "builder-tag direct";
      tag.textContent = t("builder.direct");
      $("builder-hint").textContent = t("builder.directHint");
    } else {
      tag.className = "builder-tag filtered";
      tag.textContent = t("builder.nodirect");
      $("builder-hint").textContent = t("builder.filteredHint");
    }
  }

  function copyBuilder() {
    const rows = buildFiltered();
    if (!rows.length) return;
    const text = rows.map((p) => p.address).join("\n") + "\n";
    PSPM.copyText(text).then((ok) => {
      PSPM.flash($("builder-copy"), ok
        ? t("common.copiedN", { n: fmt(rows.length) })
        : t("common.failed"));
    });
  }

  function bindBuilder() {
    ["protocol", "country", "kind", "anonymity", "speed"].forEach((key) => {
      const el = $("build-" + key);
      el.addEventListener("change", () => {
        state.build[key] = el.value;
        renderBuilder();
        applyExplorerFilters();
      });
    });
    $("build-reset").addEventListener("click", () => {
      state.build = { protocol: "", country: "", kind: "", anonymity: "", speed: "" };
      ["protocol", "country", "kind", "anonymity", "speed"].forEach((key) => { $("build-" + key).value = ""; });
      renderBuilder();
      applyExplorerFilters();
    });
    $("builder-copy").addEventListener("click", copyBuilder);
  }

  /* ------------------------------------------------------------------ */
  /* Sources                                                            */
  /* ------------------------------------------------------------------ */

  function sourceOriginLabel(origin) {
    const map = {
      "public": "🏷️ " + t("sources.public"),
      "fofa-provider": "FOFA " + t("sources.providers"),
      "fofa-api": "FOFA " + t("sources.api"),
      "fofa-endpoint": "FOFA " + t("sources.endpoints"),
      "fofa-pool": "FOFA " + t("sources.pools"),
      "fofa-sub": "FOFA " + t("sources.subs")
    };
    return map[origin] || origin;
  }

  function renderSources() {
    const sources = state.meta.sources || {};
    const origins = sources.origins || [];
    const grid = $("source-breakdown");
    if (grid) {
      grid.innerHTML = origins.map((o) =>
        '<div class="stat"><span>' + esc(sourceOriginLabel(o.origin)) + '</span><b>' + fmt(o.total) + '</b>' +
        '<small><span class="t-ok">' + fmt(o.ok) + ' ok</span> · ' + fmt(o.parsed) + ' ' + esc(t("common.parsed")) + '</small></div>'
      ).join("");
    }
    const tags = $("source-tags");
    if (tags) {
      const top = (sources.top || []).slice(0, 24);
      tags.innerHTML = top.map((s) =>
        '<span class="source-tag"><b>' + esc(s.name) + '</b> ' + fmt(s.parsed) + '</span>'
      ).join("");
    }
  }

  /* ------------------------------------------------------------------ */
  /* Countries                                                          */
  /* ------------------------------------------------------------------ */

  function renderCountries() {
    const grid = $("country-grid");
    const list = state.countries.filter((c) => c.code !== "ZZ").slice(0, 36);
    const max = Math.max(1, ...list.map((c) => c.total));
    grid.innerHTML = list.map((country) => {
      const width = Math.max(4, Math.round((country.total / max) * 100));
      const href = country.code === "ZZ"
        ? "api/v1/type/unknown.txt"
        : "api/v1/country/" + encodeURIComponent(country.code) + ".txt";
      return '<a class="country-card" href="' + href + '">' +
        '<div class="cc">' + ccBadge(country.code) + ' <b>' + esc(country.code) + '</b></div>' +
        '<div class="cname">' + esc(country.name || country.code) + '</div>' +
        '<div class="cbar"><span style="width:' + width + '%"></span></div>' +
        '<div class="cmeta">' + fmt(country.total) + ' · ' +
        '<span class="res">' + fmt(country.residential || 0) + ' ' + t("stats.residential").toLowerCase() + '</span> · ' +
        '<span class="dc">' + fmt(country.datacenter || 0) + ' ' + t("stats.datacenter").toLowerCase() + '</span></div>' +
        '</a>';
    }).join("");
  }

  /* ------------------------------------------------------------------ */
  /* Pool card                                                          */
  /* ------------------------------------------------------------------ */

  async function renderPoolCard() {
    const resolved = await PoolRouter.resolveKey();
    const pool = PoolRouter.poolOf(resolved.key);
    const pad = PoolRouter.pad(pool);
    const info = (state.meta.pools || []).find((p) => p.id === pool) || {};

    $("hero-pool-id").textContent = pad;
    $("hero-key").textContent = resolved.key;
    $("open-pool").href = "pool.html?key=" + encodeURIComponent(resolved.key);

    const bits = [
      fmt(info.total || 0) + " " + t("common.proxies"),
      fmt(info.residential || 0) + " " + t("stats.residential").toLowerCase(),
      fmt(info.datacenter || 0) + " " + t("stats.datacenter").toLowerCase()
    ];
    if (info.mobile) bits.push(fmt(info.mobile) + " " + t("stats.mobile").toLowerCase());
    $("hero-pool-meta").textContent = bits.join(" · ");

    const button = $("copy-pool");
    button.onclick = async () => {
      button.disabled = true;
      try {
        const text = await fetch("api/v1/pools/" + pad + "/all.txt", { cache: "no-store" }).then((r) => {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.text();
        });
        const count = text.split("\n").filter(Boolean).length;
        await PSPM.copyText(text);
        PSPM.flash(button, t("common.copiedN", { n: fmt(count) }));
      } catch (e) {
        PSPM.flash(button, t("common.failed"));
      } finally {
        button.disabled = false;
      }
    };
  }

  /* ------------------------------------------------------------------ */
  /* Explorer                                                           */
  /* ------------------------------------------------------------------ */

  function applyExplorerFilters() {
    state.filtered = buildFiltered();
    const key = state.sortKey;
    const dir = state.sortDir;
    state.filtered.sort((a, b) => {
      let av = a[key];
      let bv = b[key];
      if (key === "speed_ms") {
        av = av > 0 ? av : Infinity;
        bv = bv > 0 ? bv : Infinity;
      }
      if (typeof av === "string" || typeof bv === "string") {
        return dir * String(av || "").localeCompare(String(bv || ""));
      }
      return dir * ((av || 0) - (bv || 0));
    });
    state.page = 0;
    renderTable();
  }

  function rowHtml(proxy) {
    const pad = PoolRouter.pad(proxy.pool);
    const speed = proxy.speed_ms > 0 ? Math.round(proxy.speed_ms) + " ms" : "—";
    return "<tr>" +
      '<td><button class="addr" data-copy="' + esc(proxy.address) + '">' + esc(proxy.address) + "</button></td>" +
      '<td><span class="proto proto-' + esc(proxy.protocol) + '">' + esc(proxy.protocol) + "</span></td>" +
      '<td>' + ccBadge(proxy.country_code) + " " + esc(proxy.country || proxy.country_code || "Unknown") + "</td>" +
      '<td><span class="kind kind-' + esc(proxy.kind) + '">' + esc(PSPM.kindLabel(proxy.kind)) + "</span></td>" +
      "<td>" + esc(proxy.anonymity || "unknown") + "</td>" +
      "<td>" + speed + "</td>" +
      '<td><a href="api/v1/pools/' + pad + '/all.txt">' + pad + "</a></td>" +
      '<td><button class="copy" data-copy="' + esc(proxy.address) + '">' + esc(t("common.copy")) + "</button></td>" +
      "</tr>";
  }

  function renderTable() {
    const body = $("proxy-rows");
    const pages = Math.max(1, Math.ceil(state.filtered.length / state.pageSize));
    if (state.page >= pages) state.page = pages - 1;
    if (state.page < 0) state.page = 0;

    const start = state.page * state.pageSize;
    const rows = state.filtered.slice(start, start + state.pageSize);
    body.innerHTML = rows.length
      ? rows.map(rowHtml).join("")
      : '<tr><td colspan="8" style="padding:28px;text-align:center;color:var(--dim)">' + esc(t("explorer.empty")) + "</td></tr>";

    $("result-count").textContent =
      t("explorer.showing", { shown: fmt(state.filtered.length), total: fmt(state.all.length), grand: fmt(state.meta.total || state.all.length) });
    $("page-label").textContent = (state.page + 1) + " / " + pages;
    $("prev-page").disabled = state.page <= 0;
    $("next-page").disabled = state.page >= pages - 1;
  }

  function updateSortHeaders() {
    document.querySelectorAll("th[data-sort]").forEach((th) => {
      th.classList.remove("sort-asc", "sort-desc");
      if (th.dataset.sort === state.sortKey) {
        th.classList.add(state.sortDir === 1 ? "sort-asc" : "sort-desc");
      }
    });
  }

  function resetExplorer() {
    state.search = "";
    state.page = 0;
    state.sortKey = "speed_ms";
    state.sortDir = 1;
    $("search").value = "";
    updateSortHeaders();
    applyExplorerFilters();
  }

  /* ------------------------------------------------------------------ */
  /* Events                                                             */
  /* ------------------------------------------------------------------ */

  function bindEvents() {
    let searchTimer = null;
    $("search").addEventListener("input", (event) => {
      clearTimeout(searchTimer);
      const value = event.target.value;
      searchTimer = setTimeout(() => {
        state.search = value;
        renderBuilder();
        applyExplorerFilters();
      }, 120);
    });

    $("reset-filters").addEventListener("click", resetExplorer);

    document.querySelectorAll("th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.sortKey === key) state.sortDir = state.sortDir === 1 ? -1 : 1;
        else { state.sortKey = key; state.sortDir = 1; }
        updateSortHeaders();
        applyExplorerFilters();
      });
    });

    $("prev-page").addEventListener("click", () => {
      if (state.page > 0) { state.page -= 1; renderTable(); }
    });
    $("next-page").addEventListener("click", () => {
      const pages = Math.max(1, Math.ceil(state.filtered.length / state.pageSize));
      if (state.page < pages - 1) { state.page += 1; renderTable(); }
    });

    window.addEventListener("pspm:lang", () => {
      renderStats();
      buildSelectOptions();
      renderBuilder();
      renderCountries();
      renderSources();
      applyExplorerFilters();
    });
  }

  /* ------------------------------------------------------------------ */
  /* Init                                                               */
  /* ------------------------------------------------------------------ */

  async function init() {
    if (window.I18N) window.I18N.apply();
    bindEvents();
    bindBuilder();
    try {
      const [meta, countries, all, catalog] = await Promise.all([
        fetchJSON("api/v1/meta.json"),
        fetchJSON("api/v1/countries.json"),
        fetchJSON("api/v1/all.json"),
        fetchJSON("api/v1/catalog.json").catch(() => ({}))
      ]);
      state.meta = meta || {};
      state.countries = Array.isArray(countries) ? countries : [];
      state.all = Array.isArray(all) ? all : (all && Array.isArray(all.proxies) ? all.proxies : []);
      state.catalog = (catalog && Array.isArray(catalog.countries)) ? catalog : { countries: state.countries };

      renderStats();
      buildSelectOptions();
      renderBuilder();
      renderCountries();
      renderSources();
      await renderPoolCard();
      updateSortHeaders();
      applyExplorerFilters();
    } catch (error) {
      console.error(error);
      $("updated-at").textContent = t("common.unavailable");
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
