/* Pool router page: detect key, show assigned shard and sample proxies. */
(function () {
  "use strict";

  const cfg = window.PSPM_CONFIG || {};
  const POOLS = Number(cfg.pools) || 16;
  const $ = (id) => document.getElementById(id);
  const t = (key, vars) => (window.I18N ? window.I18N.t(key, vars) : key);
  const esc = PSPM.esc;
  const fmt = PSPM.fmt;
  const ccBadge = PSPM.ccBadge;

  const state = { meta: {}, pools: [], resolved: null, pool: 0, forced: null, sampleRequest: 0 };

  async function fetchJSON(url) {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) throw new Error(url + " " + response.status);
    return response.json();
  }

  function sourceLabel(source) {
    const key = "poolpage.sourcelabel." + source;
    const val = t(key);
    return val === key ? source : val;
  }

  function poolInfo(pool) {
    return state.pools.find((p) => p.id === pool) || {};
  }

  function setLinks(pool) {
    const pad = PoolRouter.pad(pool);
    const base = "api/v1/pools/" + pad + "/";
    $("pool-all").href = base + "all.txt";
    $("pool-http").href = base + "http.txt";
    $("pool-https").href = base + "https.txt";
    $("pool-socks4").href = base + "socks4.txt";
    $("pool-socks5").href = base + "socks5.txt";
    $("pool-residential-link").href = base + "residential.txt";
    $("pool-datacenter-link").href = base + "datacenter.txt";
    $("pool-mobile-link").href = base + "mobile.txt";
    $("pool-json").href = "api/v1/pools/" + pad + ".json";
    $("pool-manifest").href = "api/v1/pools.json";
  }

  function renderStats(pool) {
    const info = poolInfo(pool);
    const pad = PoolRouter.pad(pool);
    const countries = info.countries ? Object.keys(info.countries).length : 0;

    $("pool-number").textContent = pad;
    $("pool-key-display").textContent = state.resolved ? state.resolved.key : "—";
    $("pool-total").textContent = fmt(info.total || 0);
    $("pool-residential").textContent = fmt(info.residential || 0);
    $("pool-datacenter").textContent = fmt(info.datacenter || 0);
    $("pool-mobile").textContent = fmt(info.mobile || 0);
    $("pool-countries").textContent = fmt(countries);

    const bits = [
      fmt(info.total || 0) + " " + t("common.proxies"),
      fmt(info.residential || 0) + " " + t("stats.residential").toLowerCase(),
      fmt(info.datacenter || 0) + " " + t("stats.datacenter").toLowerCase()
    ];
    if (info.mobile) bits.push(fmt(info.mobile) + " " + t("stats.mobile").toLowerCase());
    if (state.forced !== null) bits.push("override");
    $("pool-meta").textContent = bits.join(" · ");
  }

  function renderAllPools(activePool) {
    const grid = $("pools-grid");
    grid.innerHTML = state.pools.map((pool) => {
      const active = pool.id === activePool ? " active" : "";
      return '<a class="pool-card' + active + '" href="pool.html?pool=' + pool.pad + '">' +
        '<div class="pid">' + pool.pad + '</div>' +
        '<div class="pcount">' + fmt(pool.total || 0) + ' ' + esc(t("common.proxies")) + '</div>' +
        '<div class="pmeta">' + fmt(pool.residential || 0) + ' ' + esc(t("stats.residential").toLowerCase()) + ' · ' +
        fmt(pool.datacenter || 0) + ' ' + esc(t("stats.datacenter").toLowerCase()) + '</div>' +
        '</a>';
    }).join("");
  }

  function sampleRow(proxy) {
    const speed = proxy.speed_ms > 0 ? Math.round(proxy.speed_ms) + " ms" : "—";
    return "<tr>" +
      '<td><button class="addr" data-copy="' + esc(proxy.address) + '">' + esc(proxy.address) + "</button></td>" +
      '<td><span class="proto proto-' + esc(proxy.protocol) + '">' + esc(proxy.protocol) + "</span></td>" +
      '<td>' + ccBadge(proxy.country_code) + " " + esc(proxy.country || proxy.country_code || "Unknown") + "</td>" +
      '<td><span class="kind kind-' + esc(proxy.kind) + '">' + esc(PSPM.kindLabel(proxy.kind)) + "</span></td>" +
      "<td>" + speed + "</td>" +
      '<td><button class="copy" data-copy="' + esc(proxy.address) + '">' + esc(t("common.copy")) + "</button></td>" +
      "</tr>";
  }

  async function renderSample(pool) {
    const request = ++state.sampleRequest;
    const pad = PoolRouter.pad(pool);
    const body = $("pool-sample-rows");
    body.innerHTML = '<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--dim)">' + esc(t("common.loading")) + '</td></tr>';
    try {
      const data = await fetchJSON("api/v1/pools/" + pad + ".json");
      if (request !== state.sampleRequest) return;
      const proxies = Array.isArray(data) ? data : (data.proxies || []);
      const rows = proxies.slice().sort((a, b) => {
        const av = a.speed_ms > 0 ? a.speed_ms : Infinity;
        const bv = b.speed_ms > 0 ? b.speed_ms : Infinity;
        return av - bv;
      }).slice(0, 25);
      body.innerHTML = rows.length
        ? rows.map(sampleRow).join("")
        : '<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--dim)">' + esc(t("builder.empty")) + '</td></tr>';
    } catch (error) {
      if (request !== state.sampleRequest) return;
      body.innerHTML = '<tr><td colspan="6" style="padding:24px;text-align:center;color:var(--red)">' + esc(t("common.unavailable")) + '</td></tr>';
    }
  }

  async function render(pool) {
    state.pool = pool;
    renderStats(pool);
    renderAllPools(pool);
    setLinks(pool);
    await renderSample(pool);
  }

  function setUpdated() {
    const when = state.meta.generated_at || cfg.generatedAt;
    const lang = window.I18N ? window.I18N.lang : "en";
    $("pool-updated").textContent = PSPM.formatDate(when, lang);
    $("footer-updated").textContent = PSPM.formatDate(when, lang);
    const lede = $("pool-lede");
    if (lede && window.I18N) lede.textContent = window.I18N.t("poolpage.lede", { pools: POOLS });
  }

  async function init() {
    if (window.I18N) window.I18N.apply();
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
      $("allpools-title").textContent = t("poolpage.allpools", { pools: POOLS });
      setUpdated();

      await render(pool);
    } catch (error) {
      console.error(error);
      $("pool-updated").textContent = t("common.unavailable");
      $("pool-meta").textContent = t("common.unavailable");
    }

    $("pool-key-input").addEventListener("keydown", (event) => {
      if (event.key === "Enter") { event.preventDefault(); $("use-key").click(); }
    });
    $("use-key").addEventListener("click", async () => {
      const value = $("pool-key-input").value.trim();
      if (!value) { $("pool-key-input").focus(); return; }
      PoolRouter.setKey(value);
      state.forced = null;
      state.resolved = { key: value, source: "manual" };
      $("key-source").textContent = sourceLabel("manual");
      const url = new URL(location.href); url.searchParams.delete("pool"); url.searchParams.set("key", value);
      history.replaceState(null, "", url);
      await render(PoolRouter.poolOf(value));
    });

    $("detect-key").addEventListener("click", async () => {
      const button = $("detect-key");
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      const label = button.textContent;
      button.textContent = t("common.loading");
      try {
      PoolRouter.clearKey();
      state.forced = null;
      state.resolved = await PoolRouter.resolveKey({ force: true });
      $("pool-key-input").value = state.resolved.key;
      $("key-source").textContent = sourceLabel(state.resolved.source);
      const url = new URL(location.href); url.searchParams.delete("pool"); url.searchParams.set("key", state.resolved.key);
      history.replaceState(null, "", url);
      await render(PoolRouter.poolOf(state.resolved.key));
      } finally { button.disabled = false; button.removeAttribute("aria-busy"); button.textContent = label; }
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
        const ok = await PSPM.copyText(text);
        PSPM.flash(button, ok ? t("common.copiedN", { n: fmt(count) }) : t("work.copyFailed"));
      } catch (error) {
        PSPM.flash(button, t("common.failed"));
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
        const ok = await PSPM.copyText(text);
        PSPM.flash(button, ok ? t("common.copiedN", { n: "JSON" }) : t("work.copyFailed"));
      } catch (error) {
        PSPM.flash(button, t("common.failed"));
      }
    });

    $("refresh-sample").addEventListener("click", () => renderSample(state.pool));

    window.addEventListener("pspm:lang", async () => {
      $("key-source").textContent = sourceLabel(state.resolved ? state.resolved.source : "");
      $("allpools-title").textContent = t("poolpage.allpools", { pools: POOLS });
      setUpdated();
      await render(state.pool);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
