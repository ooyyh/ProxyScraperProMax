/* Shared deterministic pool router (browser side). */
(function (global) {
  "use strict";

  const POOLS = Number((global.PSPM_CONFIG && global.PSPM_CONFIG.pools) || global.PSPM_POOLS || 16);
  const STORAGE_KEY = "pspm_key";

  function fnv1a(value) {
    const bytes = new TextEncoder().encode(String(value));
    let h = 2166136261;
    for (let i = 0; i < bytes.length; i++) {
      h ^= bytes[i];
      h = Math.imul(h, 16777619) >>> 0;
    }
    return h >>> 0;
  }

  function poolOf(key) {
    return fnv1a(key) % POOLS;
  }

  function pad(n) {
    return String(n).padStart(2, "0");
  }

  function poolPath(pool, file) {
    return "api/v1/pools/" + pad(pool) + "/" + (file || "all.txt");
  }

  function poolJsonPath(pool) {
    return "api/v1/pools/" + pad(pool) + ".json";
  }

  async function fetchWithTimeout(url, options, ms) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), ms || 4500);
    try {
      const response = await fetch(url, Object.assign({ cache: "no-store", signal: controller.signal }, options || {}));
      if (!response.ok) throw new Error(url + " " + response.status);
      return response;
    } finally {
      clearTimeout(timer);
    }
  }

  async function detectPublicIp() {
    const endpoints = [
      "https://api.ipify.org?format=json",
      "https://api64.ipify.org?format=json",
      "https://icanhazip.com"
    ];
    for (const url of endpoints) {
      try {
        const response = await fetchWithTimeout(url, {}, 4500);
        const text = (await response.text()).trim();
        let ip = text;
        try {
          const parsed = JSON.parse(text);
          ip = parsed.ip || parsed.address || "";
        } catch (e) { /* plain text */ }
        if (ip && /^[0-9a-fA-F:.]+$/.test(ip)) return ip;
      } catch (e) { /* try next */ }
    }
    return "";
  }

  async function resolveKey(options) {
    const opts = options || {};
    const params = new URLSearchParams(global.location.search);
    const queryKey = params.get("key") || params.get("ip");
    if (queryKey && !opts.force) {
      return { key: queryKey, source: "query" };
    }

    if (!opts.force) {
      let stored;
      try { stored = global.localStorage.getItem(STORAGE_KEY); } catch { /* storage unavailable */ }
      if (stored) return { key: stored, source: "local" };
    }

    const ip = await detectPublicIp();
    if (ip) {
      setKey(ip);
      return { key: ip, source: "ipify" };
    }

    const random = "anon-" + (global.crypto && global.crypto.randomUUID
      ? global.crypto.randomUUID()
      : Math.random().toString(36).slice(2) + Date.now().toString(36));
    setKey(random);
    return { key: random, source: "random" };
  }

  function setKey(key) {
    try { global.localStorage.setItem(STORAGE_KEY, String(key)); } catch { /* storage unavailable */ }
  }

  function clearKey() {
    try { global.localStorage.removeItem(STORAGE_KEY); } catch { /* storage unavailable */ }
  }

  global.PoolRouter = {
    POOLS: POOLS,
    STORAGE_KEY: STORAGE_KEY,
    fnv1a: fnv1a,
    poolOf: poolOf,
    pad: pad,
    poolPath: poolPath,
    poolJsonPath: poolJsonPath,
    detectPublicIp: detectPublicIp,
    resolveKey: resolveKey,
    setKey: setKey,
    clearKey: clearKey
  };
})(window);
