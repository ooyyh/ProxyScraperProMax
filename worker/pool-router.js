/**
 * ProxyScraper ProMax — Cloudflare Worker pool router.
 *
 * Routes a client to a deterministic proxy pool using CF-Connecting-IP
 * (or ?key=) and serves files from the GitHub Pages snapshot.
 *
 * Deploy:
 *   wrangler deploy
 */

const FILE_RE = /^[a-z0-9_]+(\/[a-z0-9_]+)?\.txt$/;
const ALLOWED_FILES = new Set([
  "all.txt", "http.txt", "https.txt", "socks4.txt", "socks5.txt",
  "residential.txt", "datacenter.txt", "mobile.txt", "unknown.txt",
  "fast.txt", "medium.txt", "slow.txt"
]);
const PROTOCOLS = new Set(["http", "https", "socks4", "socks5"]);
const KINDS = new Set(["residential", "datacenter", "mobile", "unknown"]);

function fnv1a(value) {
  const bytes = new TextEncoder().encode(String(value));
  let h = 2166136261;
  for (let i = 0; i < bytes.length; i++) {
    h ^= bytes[i];
    h = Math.imul(h, 16777619) >>> 0;
  }
  return h >>> 0;
}

function poolOf(key, count) {
  return fnv1a(key) % count;
}

function pad(n) {
  return String(n).padStart(2, "0");
}

function corsHeaders() {
  return {
    "access-control-allow-origin": "*",
    "access-control-allow-methods": "GET, OPTIONS",
    "access-control-allow-headers": "*",
    "access-control-max-age": "86400"
  };
}

function json(data, status = 200, cacheSeconds = 0) {
  const headers = {
    "content-type": "application/json; charset=utf-8",
    ...corsHeaders()
  };
  if (cacheSeconds > 0) headers["cache-control"] = `public, max-age=${cacheSeconds}`;
  return new Response(JSON.stringify(data, null, 2) + "\n", { status, headers });
}

function text(body, status = 200, cacheSeconds = 300) {
  return new Response(body, {
    status,
    headers: {
      "content-type": "text/plain; charset=utf-8",
      "cache-control": `public, max-age=${cacheSeconds}`,
      ...corsHeaders()
    }
  });
}

async function pagesFetch(env, path) {
  const base = (env.PAGES_BASE || "").replace(/\/$/, "");
  const url = `${base}/${String(path).replace(/^\//, "")}`;
  return fetch(url, {
    cf: { cacheTtl: 300, cacheEverything: true }
  });
}

async function servePoolFile(env, pool, file) {
  // Allow flat files, protocol/kind leaves (http/residential.txt), and
  // protocol-only leaves; reject anything else.
  const segments = file.split("/");
  if (segments.length === 1) {
    if (!ALLOWED_FILES.has(file)) {
      return json({ error: "unsupported file", allowed: [...ALLOWED_FILES] }, 400);
    }
  } else if (segments.length === 2) {
    const [a, b] = segments;
    const leaf = b.replace(/\.txt$/, "");
    const aIsProto = PROTOCOLS.has(a);
    const aIsKind = KINDS.has(a);
    const bIsProto = PROTOCOLS.has(leaf);
    const bIsKind = KINDS.has(leaf);
    const valid = (aIsProto && bIsKind) || (aIsKind && bIsProto);
    if (b !== leaf + ".txt" || !valid) {
      return json({ error: "unsupported matrix file", file }, 400);
    }
  } else {
    return json({ error: "unsupported matrix file", file }, 400);
  }
  const response = await pagesFetch(env, `api/v1/pools/${pad(pool)}/${file}`);
  if (!response.ok) return json({ error: "pool file unavailable", pool, file }, 502);
  const body = await response.text();
  return text(body, 200, 300);
}

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: corsHeaders() });
    }
    if (request.method !== "GET") {
      return json({ error: "method not allowed" }, 405);
    }

    const url = new URL(request.url);
    const count = Math.max(1, parseInt(env.POOLS || "16", 10) || 16);
    const clientKey = url.searchParams.get("key")
      || request.headers.get("CF-Connecting-IP")
      || request.headers.get("X-Forwarded-For")
      || "anonymous";

    if (url.pathname === "/" || url.pathname === "") {
      return json({
        name: "ProxyScraper ProMax pool router",
        pools: count,
        key: clientKey,
        routes: {
          "/pool": "pool for CF-Connecting-IP (JSON)",
          "/pool/{n}": "pool {n} all.txt",
          "/pool/{n}/{file}": "pool {n} file (all/http/https/socks4/socks5/residential/datacenter/mobile/unknown/fast/medium/slow)",
          "/pool/{n}/{proto}/{kind}": "pool {n} matrix leaf, e.g. /pool/07/http/residential",
          "/pool/{n}/json": "pool {n} full JSON",
          "/proxy?country=US&type=residential&protocol=http&anonymity=elite&speed=fast&limit=20": "random filtered proxies from your pool",
          "/health": "health check"
        }
      });
    }

    if (url.pathname === "/health") {
      return json({ ok: true, pools: count });
    }

    if (url.pathname === "/pool" || url.pathname === "/pool/") {
      const pool = poolOf(clientKey, count);
      const response = await pagesFetch(env, `api/v1/pools/${pad(pool)}.json`);
      if (!response.ok) return json({ error: "pool data unavailable", pool }, 502);
      const proxies = await response.json();
      return json({ key: clientKey, pool, pad: pad(pool), total: proxies.length, proxies }, 200, 300);
    }

    const poolMatch = url.pathname.match(/^\/pool\/(\d{1,2})(?:\/(.+))?$/);
    if (poolMatch) {
      const pool = parseInt(poolMatch[1], 10);
      if (!Number.isInteger(pool) || pool < 0 || pool >= count) {
        return json({ error: "pool out of range", pools: count }, 404);
      }
      const file = poolMatch[2] || "all.txt";
      if (file === "json") {
        const response = await pagesFetch(env, `api/v1/pools/${pad(pool)}.json`);
        if (!response.ok) return json({ error: "pool json unavailable", pool }, 502);
        const body = await response.text();
        return new Response(body, {
          headers: { "content-type": "application/json; charset=utf-8", "cache-control": "public, max-age=300", ...corsHeaders() }
        });
      }
      return servePoolFile(env, pool, file);
    }

    if (url.pathname === "/proxy") {
      const pool = poolOf(clientKey, count);
      const country = (url.searchParams.get("country") || "").toUpperCase();
      const type = url.searchParams.get("type") || "";
      const protocol = url.searchParams.get("protocol") || "";
      const anonymity = url.searchParams.get("anonymity") || "";
      const speed = url.searchParams.get("speed") || "";
      const limit = Math.min(Math.max(parseInt(url.searchParams.get("limit") || "20", 10) || 20, 1), 200);

      const response = await pagesFetch(env, `api/v1/pools/${pad(pool)}.json`);
      if (!response.ok) return json({ error: "pool data unavailable", pool }, 502);
      let proxies = await response.json();

      if (country) proxies = proxies.filter((p) => p.country_code === country);
      if (type) proxies = proxies.filter((p) => p.kind === type);
      if (protocol) {
        if (protocol === "https") proxies = proxies.filter((p) => p.https_capable || p.protocol === "https");
        else proxies = proxies.filter((p) => p.protocol === protocol);
      }
      if (anonymity) proxies = proxies.filter((p) => (p.anonymity || "unknown") === anonymity);
      if (speed) proxies = proxies.filter((p) => (p.speed_tier || "unknown") === speed);

      // Fisher-Yates shuffle for a fresh sample per request.
      for (let i = proxies.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [proxies[i], proxies[j]] = [proxies[j], proxies[i]];
      }
      proxies = proxies.slice(0, limit);

      const format = url.searchParams.get("format") || "json";
      if (format === "txt") {
        return text(proxies.map((p) => `${p.protocol}://${p.address}`).join("\n") + (proxies.length ? "\n" : ""), 200, 0);
      }
      return json({ key: clientKey, pool, pad: pad(pool), count: proxies.length, proxies }, 200, 0);
    }

    return json({ error: "not found", routes: ["/pool", "/pool/{n}", "/proxy", "/health"] }, 404);
  }
};
