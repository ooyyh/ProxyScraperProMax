/* Pool router page: detect key, show assigned shard and sample proxies. */
(function () {
  "use strict";

  const cfg = window.PSPM_CONFIG || {};
  const POOLS = Number(cfg.pools) || 16;
  const $ = (id) => document.getElementById(id);
  const nf = new Intl.NumberFormat("en-US");

  const state = {
    meta: {},
    pools: [],
    resolved: null,
    pool: 0,
    forced: null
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

  function sourceLabel(source) {
    return {
      query: "URL ?key= override",
      local: "saved in this browser",
      ipify: "detected public IP",
      random: "random fallback (IP lookup blocked)",
      manual: "manually entered"
    }[source] || source;
  }

  function poolInfo(pool) {
    return state.pools.find((p) => p.id === pool) || {};
  }

  function setLinks(pool) {
    const pad = PoolRouter.pad(pool);
    $("pool-all").href = "api/v1/pools/" + pad + "/all.txt";
    $("pool-http").href = "api/v1/pools/" + pad + "/http.txt";
    $("pool-socks5").href = "api/v1/pools/" + pad + "/socks5.txt";
    $("pool-residential-link").href = "api/v1/pools/" + pad + "/residential.txt";
    $("pool-datacenter-link").href = "api/v1/pools/" + pad + "/datacenter.txt";
    $("pool-json").href = "api/v1/pools/" + pad + ".json";
    $("pool-manifest").href = "api/v1/pools.json";
  }

  function renderStats(pool) {
    const info = poolInfo(pool);
    const pad = PoolRouter.pad(pool);
    const countries = info.countries ? Object.keys(info.countries).length : 0;

    $("pool-number").textContent = pad;
    $("pool-key-display").textContent = state.resolved ? state.resolved.key : "—";
    $("pool-total").textContent = nf.format(info.total || 0);
    $("pool-residential").textContent = nf.format(info.residential || 0);
    $("pool-datacenter").textContent = nf.format(info.datacenter || 0);
    $("pool-mobile").textContent = nf.format(info.mobile || 0);
    $("pool-countries").textContent = nf.format(countries);

    const bits = [
      nf.format(info.total || 0) + " proxies in pool " + pad,
      nf.format(info.residential || 0) + " residential",
      nf.format(info.datacenter || 0) + " datacenter"
    ];
    if (info.mobile) bits.push(nf.format(info.mobile) + " mobile");
    if (state.forced !== null) bits.push("manual pool override");
    $("pool-meta").textContent = bits.join(" · ");
  }

  function renderAllPools(activePool) {
    const grid = $("pools-grid");
    grid.innerHTML = state.pools.map((pool) => {
      const active = pool.id === activePool ? " active" : "";
      return '<a class="pool-card' + active + '" href="pool.html?pool=' + pool.pad + '">' +
        '<div class="pid">' + pool.pad + '</div>' +
        '<div class="pcount">' + nf.format(pool.total || 0) + ' proxies</div>' +
        '<div class="pmeta">' + nf.format(pool.residential || 0) + ' res · ' +
        nf.format(pool.datacenter || 0) + ' dc</div>' +
        '</a>';
    }).join("");
  }

  function sampleRow(proxy) {
    const speed = proxy.speed_ms > 0 ? Math.round(proxy.speed_ms) + " ms" : "—";
    const kind = { residential: "Residential", datacenter: "Datacenter", mobile: "Mobile", unknown: "Unknown" }[proxy.kind] || "Unknown";
    return "<tr>" +
      '<td><button class="addr" data-copy="' + esc(proxy.address) + '">' + esc(proxy.address) + "</button></td>" +
      '<td><span class="proto proto-' + esc(proxy.protocol) + '">' + esc(proxy.protocol) + "</span></td>" +
      '<td>' + flag(proxy.country_code) + " " + esc(proxy.country || proxy.country_code || "Unknown") + "</td>" +
      '<td><span class="kind kind-' + esc(proxy.kind) + '">' + esc(kind) + "</span></td>" +
      "<td>" + speed + "</td>" +
      '<td><button class="copy" data-copy="' + esc(proxy.address) + '">Copy</button></td>' +
      "</tr>";
  }

  async function renderSample(pool) {
    const pad = PoolRouter.pad(pool);
    const body = $("pool-sample-rows");
    body.innerHTML = '<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--dim)">Loading…</td></tr>';
    try {
      const data = await fetchJSON("api/v1/pools/" + pad + ".json");
      const proxies = Array.isArray(data) ? data : (data.proxies || []);
      const rows = proxies.slice().sort((a, b) => {
        const av = a.speed_ms > 0 ? a.speed_ms : Infinity;
        const bv = b.speed_ms > 0 ? b.speed_ms : Infinity;
        return av - bv;
      }).slice(0, 25);
      body.innerHTML = rows.length
        ? rows.map(sampleRow).join("")
        : '<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--dim)">This pool is empty right now.</td></tr>';
    } catch (error) {
      body.innerHTML = '<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--red)">Pool data unavailable.</td></tr>';
    }
  }

  async function render(pool) {
    state.pool = pool;
    renderStats(pool);
    renderAllPools(pool);
    setLinks(pool);
    await renderSample(pool);
  }

  async function init() {
    try {
      const [meta, pools] = await Promise.all([
        fetchJSON("api/v1/meta.json"),
        fetchJSON("api/v1/pools.json")
      ]);
      state.meta = meta || {};
      state.pools = Array.isArray(pools && pools.pools) ? pools.pools : [];

      const params = new URLSearchParams(location.search);
      const forcedRaw = params.get("pool");
      const forced = forcedRaw === null ? null : Number(forcedRaw);
      state.forced = Number.isInteger(forced) && forced >= 0 && forced < POOLS ? forced : null;

      state.resolved = await PoolRouter.resolveKey();
      const pool = state.forced !== null ? state.forced : PoolRouter.poolOf(state.resolved.key);

      $("pool-key-input").value = state.resolved.key;
      $("key-source").textContent = sourceLabel(state.resolved.source);
      $("pool-updated").textContent = formatDate(meta.generated_at || cfg.generatedAt);
      $("footer-updated").textContent = formatDate(meta.generated_at || cfg.generatedAt);

      await render(pool);
    } catch (error) {
      console.error(error);
      $("pool-updated").textContent = "data unavailable — run the update workflow";
      $("pool-meta").textContent = "Pool data unavailable.";
    }

    $("use-key").addEventListener("click", async () => {
      const value = $("pool-key-input").value.trim();
      if (!value) return;
      PoolRouter.setKey(value);
      state.forced = null;
      state.resolved = { key: value, source: "manual" };
      $("key-source").textContent = sourceLabel("manual");
      history.replaceState(null, "", "?key=" + encodeURIComponent(value));
      await render(PoolRouter.poolOf(value));
    });

    $("detect-key").addEventListener("click", async () => {
      PoolRouter.clearKey();
      state.forced = null;
      state.resolved = await PoolRouter.resolveKey({ force: true });
      $("pool-key-input").value = state.resolved.key;
      $("key-source").textContent = sourceLabel(state.resolved.source);
      history.replaceState(null, "", "?key=" + encodeURIComponent(state.resolved.key));
      await render(PoolRouter.poolOf(state.resolved.key));
    });

    $("copy-pool-list").addEventListener("click", async () => {
      const button = $("copy-pool-list");
      const pad = PoolRouter.pad(state.pool);
      try {
        const text = await fetch("api/v1/pools/" + pad + "/all.txt", { cache: "no-store" }).then((r) => {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.text();
        });
        const count = text.split("\n").filter(Boolean).length;
        await copyText(text);
        flash(button, "Copied " + nf.format(count) + " proxies");
      } catch (error) {
        flash(button, "No pool data");
      }
    });

    $("copy-pool-json").addEventListener("click", async () => {
      const button = $("copy-pool-json");
      const pad = PoolRouter.pad(state.pool);
      try {
        const text = await fetch("api/v1/pools/" + pad + ".json", { cache: "no-store" }).then((r) => {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.text();
        });
        await copyText(text);
        flash(button, "Copied JSON");
      } catch (error) {
        flash(button, "No pool data");
      }
    });

    $("refresh-sample").addEventListener("click", () => renderSample(state.pool));

    document.addEventListener("click", async (event) => {
      const button = event.target.closest("[data-copy]");
      if (!button) return;
      const value = button.dataset.copy;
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

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
