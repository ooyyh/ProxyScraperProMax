# ProxyScraper ProMax

[![Update Proxy Pool](https://github.com/ooyyh/ProxyScraperProMax/actions/workflows/update.yml/badge.svg)](https://github.com/ooyyh/ProxyScraperProMax/actions/workflows/update.yml)
[![GitHub Pages](https://img.shields.io/badge/pages-live-5eead4)](https://blog.ooyyh.x10.bz/ProxyScraperProMax/)
[![License: MIT](https://img.shields.io/badge/license-MIT-818cf8)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)](https://www.python.org/)

A multi-source proxy pool built on top of **ProxyScraper-Pro**, extended with
FOFA-discovered proxy pool managers and provider pages, async validation,
country + residential/datacenter/mobile classification, and deterministic
IP-routed pools.

**Live site:** <https://blog.ooyyh.x10.bz/ProxyScraperProMax/>
**Static API:** <https://blog.ooyyh.x10.bz/ProxyScraperProMax/api/v1/meta.json>

---

<!-- STATS:START -->
## Live stats

| Metric | Value |
|---|---|
| Last update | `2026-12-04T16:56:42Z` |
| Live proxies | **1,623** |
| Unique IPs | 1,252 |
| Countries | 79 |
| Residential | 956 |
| Datacenter | 632 |
| Mobile | 35 |
| HTTP / HTTPS | 1,097 / 393 |
| SOCKS4 / SOCKS5 | 58 / 468 |
| Routed pools | 16 |
<!-- STATS:END -->

## What it does

1. **Scrapes** ~90 curated public list/API endpoints plus FOFA seed catalogs
   (verified data endpoints, self-hosted ProxyPool managers, provider pages and
   API/TXT candidates).
2. **Validates** every candidate over HTTP/HTTPS/SOCKS4/SOCKS5 with a TCP
   pre-check, speed measurement and anonymity detection.
3. **Enriches** alive IPs with country, city, ISP, ASN, hosting and mobile flags
   via the ip-api batch endpoint (cached on disk between runs).
4. **Classifies** each proxy as `residential`, `datacenter`, `mobile` or
   `unknown` — the “家宽 / 机房” split.
5. **Shards** proxies into 16 deterministic pools (`fnv1a(address) % 16`).
6. **Publishes** a static dashboard and JSON/TXT API to GitHub Pages on every run.
7. **Routes clients**: `fnv1a(client_ip) % 16` gives each client IP its own pool,
   so different IPs read different shards. The optional Cloudflare Worker does
   the same server-side with `CF-Connecting-IP`.

## Features

- HTTP, HTTPS, SOCKS4 and SOCKS5 support (async `aiohttp` + `aiohttp-socks`).
- HTTPS capability probe: HTTP proxies that complete a TLS CONNECT are tagged
  `https_capable` and included in `https.txt`. The HTTPS count can overlap HTTP.
- Country, protocol, anonymity, speed-tier and residential/datacenter/mobile splits.
- Per-country and per-pool JSON + TXT files.
- 16 balanced pools with a manifest, samples and per-kind files.
- Static dashboard: search, filters, sorting, pagination, copy buttons, country grid.
- Pool router page: detects public IP, shows assigned pool, copies the list.
- Cloudflare Worker router for true server-side IP routing.
- Geo cache and previous-alive cache persisted via `actions/cache`.
- GitHub Actions workflow every 3 hours, with manual dispatch controls.

## Architecture

```
public lists ─┐
FOFA endpoints ├─► async fetch ─► dedupe ─► TCP pre-check ─► validate ─► geo/classify
FOFA pools    ─┤                                                      │
FOFA pages    ─┘                                                      ▼
                                                             16 pools + country/type splits
                                                                      │
                                                                      ▼
                                                        docs/ (static site + api/v1)
                                                                      │
                                                          GitHub Pages artifact
                                                                      │
                                              browser router / Cloudflare Worker
```

## Quick start

```bash
git clone https://github.com/ooyyh/ProxyScraperProMax.git
cd ProxyScraperProMax
python -m pip install -r requirements.txt

# full run
python -m src.main --config config.yaml

# quick local preview (fewer sources, no geo)
python -m src.main --config config.yaml --limit-sources 120 --skip-geo
python -m http.server 8080 --directory docs
```

Open <http://localhost:8080>.

### Useful flags

| Flag | Meaning |
|---|---|
| `--limit-sources N` | Only use the first N sources (debug) |
| `--max-candidates N` | Cap unique proxies handed to the validator |
| `--max-alive N` | Keep at most N alive proxies |
| `--max-geo N` | Cap new ip-api lookups per run |
| `--provider-sample N` | FOFA provider pages sampled this run |
| `--skip-validate` | Skip liveness checks (pipeline debug) |
| `--skip-geo` | Skip geo enrichment |
| `--no-precheck` | Disable the TCP reachability pre-check |
| `--no-previous` | Do not merge the previous run’s alive list |

## Output layout

```
docs/
├── index.html                 # dashboard
├── pool.html                  # IP → pool router
├── api.html                   # API reference
├── assets/                    # CSS + JS (no CDN dependencies)
└── api/v1/
    ├── meta.json              # counts, protocols, kinds, pools, sources
    ├── all.json               # full proxy objects
    ├── all.txt                # protocol://ip:port
    ├── all_ipport.txt         # unique ip:port
    ├── http.txt / https.txt / socks4.txt / socks5.txt
    ├── type/{kind}.json|.txt  # residential / datacenter / mobile / unknown
    ├── type/{kind}/{proto}.txt
    ├── country/{CC}.json|.txt
    ├── country/{CC}/{proto}.txt
    ├── country/{CC}/{kind}.txt
    ├── pools.json             # all 16 pool manifests
    ├── pools/{NN}.json        # pool metadata
    ├── pools/{NN}/all.txt     # protocol://ip:port
    ├── pools/{NN}/{proto}.txt
    ├── pools/{NN}/{kind}.txt
    ├── top.json               # 100 fastest
    ├── random.json            # 200 random
    ├── countries.json
    ├── sources.json
    └── schema.json
```

`docs/` is generated and deployed as a Pages artifact; it is intentionally
git-ignored to keep the repository small.

## API examples

```bash
BASE="https://blog.ooyyh.x10.bz/ProxyScraperProMax"

# whole pool
curl -s "$BASE/api/v1/all.txt"

# HTTP / SOCKS5 only
curl -s "$BASE/api/v1/http.txt"
curl -s "$BASE/api/v1/socks5.txt"

# country + type
curl -s "$BASE/api/v1/country/US/residential.txt"
curl -s "$BASE/api/v1/country/DE/datacenter.txt"
curl -s "$BASE/api/v1/type/mobile.txt"

# routed pool (replace 07 with your pool)
curl -s "$BASE/api/v1/pools/07/all.txt"
curl -s "$BASE/api/v1/pools/07.json"
```

### Proxy JSON shape

```json
{
  "ip": "203.0.113.10",
  "port": 8080,
  "protocol": "http",
  "address": "203.0.113.10:8080",
  "country": "United States",
  "country_code": "US",
  "city": "Ashburn",
  "isp": "Example ISP",
  "org": "Example Org",
  "asn": "AS64500",
  "asname": "EXAMPLE-ASN",
  "kind": "residential",
  "hosting": false,
  "mobile": false,
  "proxy_flag": true,
  "anonymity": "elite",
  "speed_ms": 142.3,
  "speed_tier": "fast",
  "last_checked": "2026-12-04T12:00:00Z",
  "https_capable": true,
  "pool": 7,
  "sources": ["TheSpeedX HTTP", "proxifly HTTP"]
}
```

## Pool routing

32-bit FNV-1a is used everywhere (Python, browser, Worker):

```python
def fnv1a(value: str) -> int:
    h = 2166136261
    for byte in value.encode():
        h ^= byte
        h = (h * 16777619) & 0xFFFFFFFF
    return h

client_pool = fnv1a(client_ip) % 16
proxy_pool  = fnv1a(f"{ip}:{port}") % 16
```

- Same client IP → same pool (stable across runs).
- Different client IPs → different pools (spread across shards).
- Override with `pool.html?key=anything` or `?pool=07`.
- Pools are mixed: each contains countries, protocols and kinds.

### Cloudflare Worker

`worker/pool-router.js` serves the same routing server-side:

```bash
cd worker
npx wrangler deploy
```

Set `PAGES_BASE` in `wrangler.toml` to your Pages URL. Routes:

| Route | Result |
|---|---|
| `GET /pool` | JSON pool for `CF-Connecting-IP` |
| `GET /pool/07` | `all.txt` for pool 07 |
| `GET /pool/07/socks5.txt` | filtered file |
| `GET /proxy?country=US&type=residential&limit=20` | random filtered proxies |
| `GET /health` | health check |

## FOFA seed catalog

`data/seeds/` is generated from the FOFA intelligence pack by
`tools/build_fofa_seeds.py`:

| File | Contents |
|---|---|
| `fofa_endpoints.json` | Verified / candidate data endpoints (proxy-scraper.de, skuuy, hotproxylist, pool APIs, …) |
| `fofa_pool_hosts.json` | Self-hosted ProxyPool / Proxy Manager hosts discovered by FOFA |
| `fofa_providers.json` | Provider pages, rotated daily (150 per run) |
| `fofa_api_catalog.json` | Proxy API / TXT candidates extracted from provider pages |
| `fofa_subscriptions.json` | Clash/V2Ray subscription endpoints (catalog only) |
| `fofa_sample_proxies.json` | Concrete `ip:port` samples returned by FOFA probes |

Regenerate:

```bash
python tools/build_fofa_seeds.py --fofa-dir "D:/Project2/fofa_pack/08_FOFA_自部署情报"
```

## Classification

| Kind | Signal |
|---|---|
| `residential` | ip-api `hosting=false` (home / ISP broadband) |
| `datacenter` | ip-api `hosting=true` (cloud / hosting ASN) |
| `mobile` | ip-api `mobile=true` (cellular carrier) |
| `unknown` | no geo data and no keyword match |

Fallback heuristics use ASN/org/ISP keywords (DigitalOcean, AWS, Hetzner,
Comcast, Verizon, China Telecom, Jio, etc.) when ip-api is unavailable.

## GitHub Actions

`.github/workflows/update.yml`:

- Runs every 3 hours (`23 */3 * * *`) and on manual dispatch.
- Restores `data/geo_cache.json` + `data/last_alive.json` from `actions/cache`.
- Scrapes, validates, enriches, exports, commits `README.md` + `data/state.json`.
- Uploads `docs/` as a Pages artifact and deploys it.
- Manual inputs: candidate/alive/geo caps, provider sample size, skip geo.

This repository has GitHub Pages enabled with **Source: GitHub Actions**.
If you fork it, enable Pages once under **Settings → Pages → Source: GitHub Actions**.

## Configuration

Edit `config.yaml`:

```yaml
fetch_timeout: 15
validate_timeout: 6
precheck_timeout: 3

fetch_concurrency: 100
precheck_concurrency: 1000
validate_concurrency: 600
socks_concurrency: 180

max_candidates: 20000
max_alive: 5000
max_per_source: 5000

geo:
  enabled: true
  cache_ttl_days: 7
  batch_size: 100
  max_per_run: 6000

check_https: true
https_judge_urls:
  - "https://icanhazip.com"

pools:
  count: 16

sources:
  public: true
  fofa_endpoints: true
  fofa_api_catalog: true
  fofa_pool_hosts: true
  fofa_providers: true
  fofa_samples: true
```

## Source mix

- **Public:** ProxyScrape v2/v4, ProxyScraper.com/.de, ProxyList.download,
  OpenProxyList, ProxySpace, spys.me, free-proxy-list.net, sslproxies.org,
  socks-proxy.net, hotproxylist.info, rapidproxylist.org, proxifly,
  TheSpeedX, monosans, ShiftyTR, clarketm, proxmint, Dahono, iplocate,
  hideip.me, mmpx12, prxchk, roosterkid, jetkai, GeoNode, HProxy, litport,
  ProxyNest, Skuuy and more.
- **FOFA:** verified data endpoints, ProxyPool managers, provider pages and
  API/TXT candidates.

## Notes

- Free proxies are volatile. Every snapshot is validated at scrape time, but
  uptime between runs is not guaranteed.
- Geo lookups use ip-api’s free batch endpoint; the cache keeps repeat runs fast.
- `docs/` is a build artifact; edit `web/` for the site shell and `src/` for the
  pipeline.

## License

MIT © 2026 ooyyh
