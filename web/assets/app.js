/* Dashboard: stats, explorer, country grid, pool card. */
(function () {
  "use strict";

  const cfg = window.PSPM_CONFIG || {};
  const POOLS = Number(cfg.pools) || 16;
  const $ = (id) => document.getElementById(id);
  const nf = new Intl.NumberFormat("en-US");

  const state = {
    all: [],
    meta: {},
    countries: [],
    filtered: [],
    page: 0,
    pageSize: 50,
    kind: "all",
    search: "",
    country: "",
    protocol: "",
    anonymity: "",
    sortKey: "speed_ms",
    sortDir: 1
  };

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
  }

  function flag(cc) {
    if (!cc || cc.length !== 2 || cc === "ZZ") return "🏳️";
    return String.fromCodePoint(...[...cc.toUpperCase()].map((c) => 127397 + c.charCodeAt(0)));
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

  function kindLabel(kind) {
    return { residential: "Residential", datacenter: "Datacenter", mobile: "Mobile", unknown: "Unknown" }[kind] || kind || "Unknown";
  }

  async function fetchJSON(url) {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(url + " " + response.status);
    return response.json();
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
    setTimeout(() => { button.textContent = original; }, 1600);
  }

  /* ------------------------------------------------------------------ */
  /* Stats                                                              */
  /* ------------------------------------------------------------------ */

  function renderStats() {
    const meta = state.meta || {};
    const byKind = meta.by_kind || {};
    const byProto = meta.by_protocol || {};
    const bySpeed = meta.by_speed || {};

    $("stat-total").textContent = nf.format(meta.total || 0);
    $("stat-total-sub").textContent = nf.format(meta.unique_ips || 0) + " unique IPs";
    $("stat-residential").textContent = nf.format(byKind.residential || 0);
    $("stat-residential-sub").textContent = pct(byKind.residential, meta.total);
    $("stat-datacenter").textContent = nf.format(byKind.datacenter || 0);
    $("stat-datacenter-sub").textContent = pct(byKind.datacenter, meta.total);
    $("stat-mobile").textContent = nf.format(byKind.mobile || 0);
    $("stat-mobile-sub").textContent = pct(byKind.mobile, meta.total);
    $("stat-countries").textContent = nf.format(meta.countries || 0);
    $("stat-countries-sub").textContent = "geo-tagged";
    $("stat-fast").textContent = nf.format(bySpeed.fast || 0);
    $("stat-fast-sub").textContent = nf.format(bySpeed.medium || 0) + " medium";

    $("hero-total").textContent = nf.format(meta.total || 0);
    $("hero-countries").textContent = nf.format(meta.countries || 0);

    $("updated-at").textContent = formatDate(meta.generated_at || cfg.generatedAt);
    $("footer-updated").textContent = formatDate(meta.generated_at || cfg.generatedAt);

    const protoBits = ["http", "https", "socks4", "socks5"]
      .map((p) => p.toUpperCase() + " " + nf.format(byProto[p] || 0))
      .join(" · ");
    const totalEl = $("stat-total");
    if (totalEl) totalEl.title = protoBits;
  }

  function pct(value, total) {
    if (!total) return "0%";
    return Math.round((Number(value || 0) / Number(total)) * 100) + "% of pool";
  }

  /* ------------------------------------------------------------------ */
  /* Countries                                                          */
  /* ------------------------------------------------------------------ */

  function renderCountryOptions() {
    const select = $("filter-country");
    select.innerHTML = '<option value="">All countries</option>';
    state.countries.forEach((country) => {
      const option = document.createElement("option");
      option.value = country.code;
      option.textContent = flag(country.code) + " " + country.name + " (" + nf.format(country.total) + ")";
      select.appendChild(option);
    });
  }

  function renderCountries() {
    const grid = $("country-grid");
    const countries = state.countries.filter((c) => c.code !== "ZZ").slice(0, 30);
    const list = countries.length ? countries : state.countries.slice(0, 30);
    const max = Math.max(1, ...list.map((c) => c.total));
    grid.innerHTML = list.map((country) => {
      const width = Math.max(4, Math.round((country.total / max) * 100));
      const href = country.code === "ZZ"
        ? "api/v1/type/unknown.txt"
        : "api/v1/country/" + encodeURIComponent(country.code) + ".txt";
      return '<a class="country-card" href="' + href + '">' +
        '<div class="cc">' + flag(country.code) + ' <b>' + esc(country.code) + '</b></div>' +
        '<div class="cname">' + esc(country.name || country.code) + '</div>' +
        '<div class="cbar"><span style="width:' + width + '%"></span></div>' +
        '<div class="cmeta">' + nf.format(country.total) + ' proxies · ' +
        '<span class="res">' + nf.format(country.residential || 0) + ' res</span> · ' +
        '<span class="dc">' + nf.format(country.datacenter || 0) + ' dc</span></div>' +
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
      nf.format(info.total || 0) + " proxies",
      nf.format(info.residential || 0) + " residential",
      nf.format(info.datacenter || 0) + " datacenter"
    ];
    if (info.mobile) bits.push(nf.format(info.mobile) + " mobile");
    $("hero-pool-meta").textContent = bits.join(" · ");

    const button = $("copy-pool");
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        const text = await fetch("api/v1/pools/" + pad + "/all.txt", { cache: "no-store" }).then((r) => {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.text();
        });
        const count = text.split("\n").filter(Boolean).length;
        await copyText(text);
        flash(button, "Copied " + nf.format(count) + " proxies");
      } catch (e) {
        flash(button, "No pool data");
      } finally {
        button.disabled = false;
      }
    });
  }

  /* ------------------------------------------------------------------ */
  /* Explorer                                                           */
  /* ------------------------------------------------------------------ */

  function applyFilters() {
    const query = state.search.trim().toLowerCase();
    state.filtered = state.all.filter((proxy) => {
      if (state.kind !== "all" && proxy.kind !== state.kind) return false;
      if (state.country && (proxy.country_code || "ZZ") !== state.country) return false;
      if (state.protocol) {
        if (state.protocol === "https") {
          if (!(proxy.https_capable || proxy.protocol === "https")) return false;
        } else if (proxy.protocol !== state.protocol) {
          return false;
        }
      }
      if (state.anonymity && (proxy.anonymity || "unknown") !== state.anonymity) return false;
      if (query) {
        const haystack = [
          proxy.address, proxy.country, proxy.country_code, proxy.isp, proxy.org,
          proxy.asname, proxy.asn, proxy.source, (proxy.sources || []).join(" ")
        ].join(" ").toLowerCase();
        if (!haystack.includes(query)) return false;
      }
      return true;
    });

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
      '<td>' + flag(proxy.country_code) + " " + esc(proxy.country || proxy.country_code || "Unknown") + "</td>" +
      '<td><span class="kind kind-' + esc(proxy.kind) + '">' + esc(kindLabel(proxy.kind)) + "</span></td>" +
      "<td>" + esc(proxy.anonymity || "unknown") + "</td>" +
      "<td>" + speed + "</td>" +
      '<td><a href="api/v1/pools/' + pad + '/all.txt">' + pad + "</a></td>" +
      '<td><button class="copy" data-copy="' + esc(proxy.address) + '">Copy</button></td>' +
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
      : '<tr><td colspan="8" style="padding:28px;text-align:center;color:var(--dim)">No proxies match these filters.</td></tr>';

    $("result-count").textContent =
      nf.format(state.filtered.length) + " of " + nf.format(state.all.length) + " proxies";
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

  function resetFilters() {
    state.kind = "all";
    state.search = "";
    state.country = "";
    state.protocol = "";
    state.anonymity = "";
    state.page = 0;
    state.sortKey = "speed_ms";
    state.sortDir = 1;

    $("search").value = "";
    $("filter-country").value = "";
    $("filter-protocol").value = "";
    $("filter-anonymity").value = "";
    document.querySelectorAll("#kind-tabs button").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.kind === "all");
    });
    updateSortHeaders();
    applyFilters();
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
        applyFilters();
      }, 120);
    });

    $("filter-country").addEventListener("change", (event) => {
      state.country = event.target.value;
      applyFilters();
    });
    $("filter-protocol").addEventListener("change", (event) => {
      state.protocol = event.target.value;
      applyFilters();
    });
    $("filter-anonymity").addEventListener("change", (event) => {
      state.anonymity = event.target.value;
      applyFilters();
    });
    $("reset-filters").addEventListener("click", resetFilters);

    $("kind-tabs").addEventListener("click", (event) => {
      const button = event.target.closest("button[data-kind]");
      if (!button) return;
      state.kind = button.dataset.kind;
      document.querySelectorAll("#kind-tabs button").forEach((btn) => {
        btn.classList.toggle("active", btn === button);
      });
      applyFilters();
    });

    document.querySelectorAll("th[data-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.sortKey === key) {
          state.sortDir = state.sortDir === 1 ? -1 : 1;
        } else {
          state.sortKey = key;
          state.sortDir = 1;
        }
        updateSortHeaders();
        applyFilters();
      });
    });

    $("prev-page").addEventListener("click", () => {
      if (state.page > 0) {
        state.page -= 1;
        renderTable();
      }
    });
    $("next-page").addEventListener("click", () => {
      const pages = Math.max(1, Math.ceil(state.filtered.length / state.pageSize));
      if (state.page < pages - 1) {
        state.page += 1;
        renderTable();
      }
    });

    // Copy delegation: addresses, row copy buttons, API cards, base URL.
    document.addEventListener("click", async (event) => {
      const button = event.target.closest("[data-copy], [data-copy-url], [data-copy-target]");
      if (!button) return;
      let value = "";
      if (button.dataset.copy) {
        value = button.dataset.copy;
      } else if (button.dataset.copyUrl) {
        value = new URL(button.dataset.copyUrl, location.href).href;
      } else if (button.dataset.copyTarget) {
        const target = document.getElementById(button.dataset.copyTarget);
        value = target ? target.textContent.trim() : "";
      }
      if (!value) return;
      const ok = await copyText(value);
      if (button.classList.contains("addr")) {
        button.style.color = ok ? "var(--teal)" : "var(--red)";
        setTimeout(() => { button.style.color = ""; }, 800);
      } else {
        flash(button, ok ? "Copied" : "Failed");
      }
    });
  }

  /* ------------------------------------------------------------------ */
  /* Init                                                               */
  /* ------------------------------------------------------------------ */

  async function init() {
    bindEvents();
    try {
      const [meta, countries, all] = await Promise.all([
        fetchJSON("api/v1/meta.json"),
        fetchJSON("api/v1/countries.json"),
        fetchJSON("api/v1/all.json")
      ]);
      state.meta = meta || {};
      state.countries = Array.isArray(countries) ? countries : [];
      state.all = Array.isArray(all) ? all : (all && Array.isArray(all.proxies) ? all.proxies : []);

      renderStats();
      renderCountryOptions();
      renderCountries();
      await renderPoolCard();
      updateSortHeaders();
      applyFilters();
    } catch (error) {
      console.error(error);
      $("updated-at").textContent = "data unavailable — run the update workflow";
      $("footer-updated").textContent = "—";
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
