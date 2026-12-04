#!/usr/bin/env python3
"""Build compact FOFA seed catalogs for ProxyScraper ProMax.

Reads the FOFA intelligence pack (proxy endpoints, verified pages, pool hosts,
API catalogs) and writes deduplicated seed files under data/seeds/. The seed
files are committed so the scraper works without the original pack.

Usage:
    python tools/build_fofa_seeds.py --fofa-dir "D:/Project2/fofa_pack/08_FOFA_自部署情报"
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


BAD_FRAGMENTS = (
    "localhost", "127.0.0.1", "0.0.0.0", "llms.txt", "panel.adkynet",
    "soradas", "life-ranger", "kubernetes", "0.zone", ".png", ".jpg",
    ".jpeg", ".svg", ".css", ".js", ".ico", ".woff", "/blog/", "/article",
    "/news/", "/wiki/", "/forum/", "/category/", "/tag/", "/shop/",
    "/product/", "/coupon", "/checker", "/assets/",
)

GOOD_ENDPOINT = re.compile(
    r"(proxy|proxies|getip|get_proxy|getproxy|proxy_list|proxy-list|free-proxy|"
    r"socks|http\.txt|socks[45]?\.txt|all\.txt|proxies\.(json|csv|txt))",
    re.I,
)

POOL_TITLE = re.compile(
    r"(proxy\s*pool|proxypool|proxy_pool|proxy\s*manager|proxy\s*pool\s*manager|"
    r"free\s*proxy\s*pool|socks5\s*proxy)",
    re.I,
)


def load_json(path: Path, default):
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            return json.load(fh)
    except Exception:
        return default


def ok_endpoint(url: str) -> bool:
    if not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return False
    low = url.lower()
    if any(fragment in low for fragment in BAD_FRAGMENTS):
        return False
    return bool(GOOD_ENDPOINT.search(low))


def dedupe(items: list[dict], key) -> list[dict]:
    seen = set()
    out = []
    for item in items:
        value = key(item)
        if not value or value in seen:
            continue
        seen.add(value)
        out.append(item)
    return out


def normalize_url(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith(("http://", "https://")):
        return value.rstrip("/")
    return "http://" + value.rstrip("/")


def build_endpoints(fofa_dir: Path) -> list[dict]:
    items: list[dict] = []

    data = load_json(fofa_dir / "proxy_endpoints.json", {})
    for entry in data.get("data_endpoints", []) if isinstance(data, dict) else []:
        url = entry.get("endpoint", "")
        if ok_endpoint(url):
            items.append({"url": url, "origin": "fofa-endpoint", "note": entry.get("host", "")})

    live = load_json(fofa_dir / "proxy_live.json", [])
    for entry in live if isinstance(live, list) else []:
        if entry.get("ok") and entry.get("kind") == "data":
            url = entry.get("endpoint", "")
            if ok_endpoint(url):
                items.append({"url": url, "origin": "fofa-live", "note": entry.get("host", "")})

    txt_path = fofa_dir / "proxy_endpoints.txt"
    if txt_path.exists():
        for line in txt_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if ok_endpoint(line):
                items.append({"url": line, "origin": "fofa-curated", "note": ""})

    aggregated = load_json(fofa_dir / "proxy_aggregated.json", [])
    for entry in aggregated if isinstance(aggregated, list) else []:
        if entry.get("src") == "FOFA":
            url = entry.get("url", "")
            if ok_endpoint(url):
                items.append({"url": url, "origin": "fofa-aggregated", "note": entry.get("note", "")})

    items = dedupe(items, lambda x: x["url"])
    out = []
    for item in items[:300]:
        low = item["url"].lower()
        if "socks5" in low:
            hint = "socks5"
        elif "socks4" in low:
            hint = "socks4"
        else:
            hint = "auto"
        out.append({
            "url": item["url"],
            "protocol_hint": hint,
            "origin": item["origin"],
            "note": str(item.get("note") or "")[:120],
        })
    return out


def parse_pool_hosts_file(fofa_dir: Path) -> list[dict]:
    path = fofa_dir / "proxy_by_type.txt"
    out = []
    if not path.exists():
        return out
    text = path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        match = re.match(r"\s*(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})\s+(.*)", line)
        if not match:
            continue
        ip, port, title = match.group(1), match.group(2), match.group(3).strip()
        out.append({
            "base": f"http://{ip}:{port}",
            "host": ip,
            "port": int(port),
            "title": title[:80],
            "origin": "fofa-type",
        })
    return out


def build_pool_hosts(fofa_dir: Path) -> list[dict]:
    items = parse_pool_hosts_file(fofa_dir)
    raw = load_json(fofa_dir / "fofa_proxy_raw.json", {})
    rows = raw.get("rows", []) if isinstance(raw, dict) else []
    pool_ports = {3000, 5000, 5010, 8000, 8001, 8080, 8081, 8082, 8090, 8899, 9000, 18080}

    for row in rows:
        blob = f"{row.get('title') or ''} {row.get('server') or ''}"
        if not POOL_TITLE.search(blob):
            continue
        host = (row.get("host") or "").strip()
        ip = (row.get("ip") or "").strip()
        try:
            port = int(str(row.get("port") or "0"))
        except ValueError:
            port = 0
        if not ip or port not in pool_ports:
            continue
        scheme = "https" if host.startswith("https://") else "http"
        items.append({
            "base": f"{scheme}://{ip}:{port}",
            "host": ip,
            "port": port,
            "title": (row.get("title") or "Proxy Pool Manager")[:80],
            "origin": "fofa-raw",
        })

    final = load_json(fofa_dir / "proxy_final.json", [])
    for row in final if isinstance(final, list) else []:
        blob = row.get("title") or ""
        if not POOL_TITLE.search(blob):
            continue
        host = (row.get("host") or "").strip()
        if not host:
            continue
        items.append({
            "base": normalize_url(host),
            "host": row.get("ip") or "",
            "port": int(row.get("port") or 0) if str(row.get("port") or "").isdigit() else 0,
            "title": blob[:80],
            "origin": "fofa-final",
        })

    items = dedupe(items, lambda x: x.get("base", "").lower())
    items.sort(key=lambda x: (x.get("origin") != "fofa-type", x.get("base", "")))
    return items[:500]


def build_providers(fofa_dir: Path) -> list[dict]:
    items: list[dict] = []
    final = load_json(fofa_dir / "proxy_final.json", [])
    for row in final if isinstance(final, list) else []:
        title = (row.get("title") or "").strip()
        tag = row.get("tag") or ""
        host = (row.get("host") or "").strip()
        if not host:
            continue
        low = title.lower()
        if "proxy" not in low and tag not in ("proxy-en", "free-proxy"):
            continue
        items.append({
            "url": normalize_url(host),
            "title": title[:120],
            "tag": tag,
            "origin": "fofa-final",
        })

    daily = load_json(fofa_dir / "proxy_daily_results.json", {})
    results = daily.get("results", []) if isinstance(daily, dict) else []
    for row in results:
        if not str(row.get("verdict", "")).startswith("★"):
            continue
        title = (row.get("title") or "").strip()
        url = (row.get("url") or "").strip()
        low = title.lower()
        if not url or ("proxy" not in low and "socks" not in low and not row.get("sample_ip")):
            continue
        items.append({
            "url": normalize_url(url),
            "title": title[:120],
            "tag": row.get("src_tag") or "proxy-daily",
            "origin": "fofa-daily",
        })

    items = dedupe(items, lambda x: re.sub(r"^https?://(www\.)?", "", x["url"]).split("/")[0].lower())
    return items[:1200]


def build_api_catalog(fofa_dir: Path) -> list[dict]:
    data = load_json(fofa_dir / "proxy_api_final.json", [])
    items = []
    for entry in data if isinstance(data, list) else []:
        for url in (entry.get("apis") or []) + (entry.get("txts") or []):
            if ok_endpoint(url):
                items.append({
                    "url": url,
                    "note": (entry.get("title") or "")[:100],
                    "origin": "fofa-api-final",
                })
    items = dedupe(items, lambda x: x["url"])
    return items[:800]


def build_subscriptions(fofa_dir: Path) -> list[dict]:
    data = load_json(fofa_dir / "proxy_endpoints.json", {})
    items = []
    for entry in data.get("sub_endpoints", []) if isinstance(data, dict) else []:
        url = entry.get("endpoint", "")
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            items.append({
                "url": url,
                "title": (entry.get("title") or "")[:120],
                "host": entry.get("host", ""),
            })
    items = dedupe(items, lambda x: x["url"])
    return items[:80]


def build_sample_proxies(fofa_dir: Path) -> list[dict]:
    """Extract the concrete ip:port samples FOFA probes already returned."""
    items: list[dict] = []

    live = load_json(fofa_dir / "proxy_live.json", [])
    for entry in live if isinstance(live, list) else []:
        endpoint = (entry.get("endpoint") or "").lower()
        proto = "socks5" if "socks5" in endpoint else "socks4" if "socks4" in endpoint else "http"
        for raw in entry.get("ips") or []:
            match = re.search(r"((?:\d{1,3}\.){3}\d{1,3}):(\d{2,5})", str(raw))
            if match:
                items.append({
                    "address": f"{match.group(1)}:{match.group(2)}",
                    "protocol": proto,
                    "origin": "fofa-live-sample",
                    "note": entry.get("host", "")[:80],
                })

    aggregated = load_json(fofa_dir / "proxy_aggregated.json", [])
    for entry in aggregated if isinstance(aggregated, list) else []:
        blob = f"{entry.get('name') or ''} {entry.get('url') or ''}".lower()
        proto = "socks5" if "socks5" in blob else "socks4" if "socks4" in blob else "http"
        for raw in entry.get("sample") or []:
            match = re.search(r"(?:(socks[45])://)?((?:\d{1,3}\.){3}\d{1,3}):(\d{2,5})", str(raw))
            if not match:
                continue
            prefix = match.group(1)
            items.append({
                "address": f"{match.group(2)}:{match.group(3)}",
                "protocol": prefix or proto,
                "origin": "fofa-aggregated-sample",
                "note": (entry.get("name") or "")[:80],
            })

    items = dedupe(items, lambda x: x["address"])
    return items[:2000]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fofa-dir", default="D:/Project2/fofa_pack/08_FOFA_自部署情报")
    parser.add_argument("--out", default="data/seeds")
    args = parser.parse_args()

    fofa_dir = Path(args.fofa_dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not fofa_dir.exists():
        raise SystemExit(f"FOFA pack not found: {fofa_dir}")

    endpoints = build_endpoints(fofa_dir)
    pools = build_pool_hosts(fofa_dir)
    providers = build_providers(fofa_dir)
    catalog = build_api_catalog(fofa_dir)
    subs = build_subscriptions(fofa_dir)
    samples = build_sample_proxies(fofa_dir)

    def write(name: str, data) -> None:
        path = out_dir / name
        with path.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        print(f"{name}: {len(data)}")

    write("fofa_endpoints.json", endpoints)
    write("fofa_pool_hosts.json", pools)
    write("fofa_providers.json", providers)
    write("fofa_api_catalog.json", catalog)
    write("fofa_subscriptions.json", subs)
    write("fofa_sample_proxies.json", samples)

    readme = f"""# FOFA seed catalog

Generated from the FOFA intelligence pack:

- `fofa_endpoints.json` — {len(endpoints)} verified / candidate data endpoints
- `fofa_pool_hosts.json` — {len(pools)} self-hosted proxy pool / manager hosts
- `fofa_providers.json` — {len(providers)} provider pages (rotated per run)
- `fofa_api_catalog.json` — {len(catalog)} proxy API / TXT candidates
- `fofa_subscriptions.json` — {len(subs)} subscription endpoints
- `fofa_sample_proxies.json` — {len(samples)} concrete ip:port samples

Regenerate with:

```bash
python tools/build_fofa_seeds.py --fofa-dir "<path-to-fofa-pack>"
```
"""
    (out_dir / "README.md").write_text(readme, encoding="utf-8")
    print(f"seed README written to {out_dir / 'README.md'}")


if __name__ == "__main__":
    main()
