# ProxyScraper ProMax

[![Update Proxy Pool](https://github.com/ooyyh/ProxyScraperProMax/actions/workflows/pool-update.yml/badge.svg)](https://github.com/ooyyh/ProxyScraperProMax/actions/workflows/pool-update.yml)
[![GitHub Pages](https://img.shields.io/badge/pages-live-5eead4)](https://ip.ooyyh.cc.cd/)
[![License: MIT](https://img.shields.io/badge/license-MIT-818cf8)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)](https://www.python.org/)

A multi-source proxy pool built on top of **ProxyScraper-Pro**, extended with
FOFA-discovered proxy pool managers and provider pages, async validation,
country + residential/datacenter/mobile classification, and deterministic
IP-routed pools.

**Live site:** <https://ip.ooyyh.cc.cd/>
**Static API:** <https://ip.ooyyh.cc.cd/api/v1/meta.json>

---

<!-- STATS:START -->
## Live stats

| Metric | Value |
|---|---|
| Last update | `2026-12-24T02:34:58Z` |
| Live proxies | **2,465** |
| Unique IPs | 1,903 |
| Countries | 101 |
| Residential | 1,747 |
| Datacenter | 683 |
| Mobile | 35 |
| HTTP / HTTPS | 1,858 / 1,501 |
| SOCKS4 / SOCKS5 | 71 / 536 |
| Web usable (HTTPS) | 2,465 |
| OpenAI verified group | 1,417 |
| Client feed | 100 |
| Sources (ok / total) | 518 / 1,794 |
| Routed pools | 16 |
<!-- STATS:END -->

## What it does

1. **Scrapes** 120+ curated public list/API endpoints plus FOFA seed catalogs
   (verified data endpoints, self-hosted ProxyPool managers, provider pages and
   API/TXT candidates).
2. **Validates** every candidate over HTTP/HTTPS/SOCKS4/SOCKS5 with a TCP
   pre-check, speed measurement and anonymity detection.
3. **Enriches** alive IPs with country, city, ISP, ASN, hosting and mobile flags
   via the ip-api batch endpoint (cached on disk between runs).
4. **Classifies** each proxy as `residential`, `datacenter`, `mobile` or
   `unknown` 鈥?the 鈥滃瀹?/ 鏈烘埧鈥?split.
5. **Shards** proxies into 16 deterministic pools (`fnv1a(address) % 16`).
6. **Publishes** a static dashboard and JSON/TXT API to GitHub Pages on every run.
7. **Routes clients**: `fnv1a(client_ip) % 16` gives each client IP its own pool,
   so different IPs read different shards. The optional Cloudflare Worker does
   the same server-side with `CF-Connecting-IP`.

## Features

- **Strict checks ported from [yuripu1997/proxy-pool](https://github.com/yuripu1997/proxy-pool):**
  - A fresh random `?_pc=<nonce>` query string on every judge request defeats
    proxy/upstream caching that would replay a fake IP echo.
  - Explicit per-proxy `verdict`: `ok`, `not_a_proxy` (HTML homepage rejected
    on the first judge), `auth_required` (407), `target_limited` (judge
    throttling, retried), `timeout`, `tls_error`, `transparent`, `dead`.
  - Transparent proxies (exit IP == runner IP) are dropped by default
    (`drop_transparent: true`).
  - **Real-target probe** against `https://api.openai.com/v1/models`:
    HTTP 200/401 = usable (`real_ok`), 403 = blocked, 000 = unreachable.
    Results are cached for `real_target_fresh_hours` (6h). Uses curl
    (`real_target_engine: curl`, proxy-pool style) so an optional
    `upstream_proxy` / `PSPM_UPSTREAM_PROXY` (e.g. `http://127.0.0.1:7897`)
    can `--preproxy` the probe when the host cannot reach OpenAI directly.
  - **Usability gate** (`require_usability: true`): the exported pool keeps
    proxies that proved HTTPS works for normal websites (`usable = https_capable
    OR web_tls OR real_tls`) **or** passed the OpenAI real-target probe
    (`openai_ok = real_ok`). OpenAI-verified proxies are also exported as a
    separate group (`web.txt` = normal-web HTTPS usable, `openai.txt` =
    OpenAI group, `feed.txt` = OpenAI group capped at 100). HTTP-echo-only
    proxies are still dropped.
  - **Direct ingest** from the high-yield sources (`ProxyScrape v4 SOCKS5`,
    `monosans SOCKS5`, `hideip.me HTTP`, ...) straight through the real target,
    fixing echo-endpoint false negatives for SOCKS proxies.
  - Consecutive-failure eviction (`max_fail: 3`) persisted in `data/streaks.json`.
  - Optional Webshare API (`webshare_key` or env `WEBSHARE_KEY`; free tier = 10
    authenticated proxies) and fixed `static_proxies`.
- HTTP, HTTPS, SOCKS4 and SOCKS5 support (async `aiohttp` + `aiohttp-socks`,
  including optional proxy `username`/`password` authentication).
- HTTPS capability probe: HTTP proxies that complete a TLS CONNECT are tagged
  `https_capable` and included in `https.txt`. The HTTPS count can overlap HTTP.
- Real-target exports: `openai.txt` / `openai.json` / `openai_uri.txt` plus the
  client feed `feed.txt` / `feed.json` (real-target verified, HTTPS-capable,
  http/https/socks5, hard cap 100, fastest first).
- Country, protocol, anonymity, speed-tier and residential/datacenter/mobile splits.
- **Fine-grained matrix**: fetch any `protocol 脳 country 脳 type` combination
  directly, e.g. `country/US/http/residential.txt` = HTTP 路 US 路 residential.
- **In-browser builder**: pick protocol/country/type/anonymity/speed and get the
  live count plus a direct download link (or a client-side filtered list).
- **EN / 涓枃 UI toggle** with browser-language detection and `?lang=` override.
- Per-country and per-pool JSON + TXT files, including the matrix leaves.
- 16 balanced pools with a manifest, samples and per-kind files.
- Static dashboard: search, filters, sorting, pagination, copy buttons, country grid.
- Pool router page: detects public IP, shows assigned pool, copies the list.
- Cloudflare Worker router for true server-side IP routing (matrix paths supported).
- Geo cache and previous-alive cache persisted via `actions/cache`.
- GitHub Actions workflow hourly, with manual dispatch controls.

### Collection and validation quality

- Source responses are read through EOF (bounded at 8 MB), including delayed
  chunks. Up to 20,000 records are parsed per source. New protocol lists from
  ProxyScrape, ErcinDedeoglu, ObcbO, SevenworksDev and r00tee complement direct
  Proxifly feeds and missing HTTPS lists; each added URL was checked for a
  successful response and parseable proxy records on 2026-12-06.
- The 60,000-candidate budget prioritizes proxies verified in the previous run,
  then distributes remaining capacity across HTTP and SOCKS. Multiple formats
  from the same publisher count as one endorsement. HTTP and HTTPS-list entries
  for one address share a candidate and receive a fresh CONNECT check.
- Every successful run publishes and saves **all** verified nodes by default
  (`max_alive: 0` means unlimited). Previously verified nodes cannot be
  evicted by the candidate cap: if history exceeds the budget, all history is
  rechecked and new discovery waits. Each next snapshot contains surviving old
  nodes plus newly verified nodes. `previous_candidates`, `previous_alive`,
  `new_alive` and `retained_for_next_run` make this rolling retention visible.
- For an export-only change, `--republish-cached` republishes the complete last
  verified snapshot after matching it against the published metadata. It keeps
  the original generation and per-node check times; it does not revalidate.
- A proxy must return a valid public exit IP from an echo endpoint. TCP-only
  reachability, login pages and arbitrary HTTP 200 responses do not qualify.
  HTTPS is attempted even when plain HTTP fails, with certificate validation
  enabled. Missing SOCKS support fails the run instead of publishing unchecked
  proxies. Cached liveness and HTTPS claims are cleared before checking.
- Use the **HTTPS verified** tab (`?protocol=https`) for HTTP proxies that
  completed an HTTPS IP echo through CONNECT with target certificate validation.
  Source protocol labels alone never qualify. Dedicated exports are
  `api/v1/https.txt` (IP:port), `api/v1/https_uri.txt` (http://IP:port) and
  `api/v1/https.json` (objects with check times). Configure these as HTTP proxies
  for HTTPS destinations. This does not promise access to every destination;
  SOCKS proxies remain in their separate lists.
- TCP and validation concurrency are bounded; each run retries at most 1,500
  promising TCP failures and 1,500 transient validation failures with lower
  concurrency. Judges rotate across independent echo services. Anonymity is
  marked unknown unless the response provides evidence; response headers alone
  do not establish elite anonymity.
- `meta.json` reports candidates, TCP failures, application failures, recovered
  proxies, judge health and per-judge error counts. `sources.json` adds `alive`
  contributions and response truncation. Source totals distinguish responses
  (`ok`), lists with records (`usable`) and sources contributing verified proxies
  (`productive`). Contributions can overlap across sources. `survival_rate` is
  verified proxies divided by candidates, not a promise of availability later
  or from another network.

Run the offline network/parser regressions (also required by the publish workflow):

```bash
uv run --no-project --with aiohttp --with aiohttp-socks --with pyyaml python -m unittest discover -s tests -v
```

`tests/test_proxy_pool_port.py` covers the proxy-pool port with local fake
HTTP/SOCKS5 proxy + judge servers: source registry and priorities, nonce
cache-busting, not_a_proxy early exit, 407 auth_required, rate-limit
transients, transparent dropping, real-target probe over HTTP and SOCKS5,
direct ingest, OpenAI/feed exports, 3-strike eviction, and a full end-to-end
pipeline run.

## Architecture

```
public lists 鈹€鈹?
FOFA endpoints 鈹溾攢鈻?async fetch 鈹€鈻?dedupe 鈹€鈻?TCP pre-check 鈹€鈻?validate 鈹€鈻?geo/classify
FOFA pools    鈹€鈹?                                                     鈹?
FOFA pages    鈹€鈹?                                                     鈻?
                                                             16 pools + country/type splits
                                                                      鈹?
                                                                      鈻?
                                                        docs/ (static site + api/v1)
                                                                      鈹?
                                                          GitHub Pages artifact
                                                                      鈹?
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

### Web workspace

The explorer uses one result set for search, protocol / country / network filters,
copying and TXT / JSON exports. Select individual rows (including across pages) to
export a subset, or leave them unselected to export all matching results. TXT and
copy default to `protocol://ip:port`; the format selector also offers `ip:port`.
Changing a filter clears the selection. **Share filters** copies a URL that restores
the current search and filters. Click a country or a summary card to filter the list,
and press `/` to focus search. Light / dark appearance and EN / 中文 preferences persist.

Browser regression checks use temporary fixtures and do not run the scraper or
modify proxy data. With Chrome installed:

```bash
uv run --no-project --with playwright --with pyyaml python scripts/check-ui.py
```

To rebuild the HTML / CSS / JS using an existing `docs/api/v1` snapshot:

```bash
uv run --no-project --with pyyaml python -c "from pathlib import Path; import json; from src.config import load_config; from src.site import build_site; root=Path.cwd(); build_site(load_config('config.yaml', root=root), json.loads((root/'docs/api/v1/meta.json').read_text())['generated_at'])"
```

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
| `--no-previous` | Do not merge the previous run's alive list |
| `--skip-real-target` | Disable the real-target (OpenAI) probe |
| `--skip-direct` | Disable direct real-target ingest |

## Output layout

```
docs/
鈹溾攢鈹€ index.html                 # dashboard
鈹溾攢鈹€ pool.html                  # IP 鈫?pool router
鈹溾攢鈹€ api.html                   # API reference
鈹溾攢鈹€ assets/                    # CSS + JS (no CDN dependencies)
鈹斺攢鈹€ api/v1/
    鈹溾攢鈹€ meta.json              # counts, protocols, kinds, pools, sources
    鈹溾攢鈹€ catalog.json           # every facet count (drives the UI builder)
    鈹溾攢鈹€ all.json               # full proxy objects
    鈹溾攢鈹€ all.txt                # protocol://ip:port
    鈹溾攢鈹€ all_ipport.txt         # unique ip:port
    鈹溾攢鈹€ http.txt / https.txt / socks4.txt / socks5.txt
    鈹溾攢鈹€ web.txt / web_uri.txt / web.json             # normal-web HTTPS usable
    鈹溾攢鈹€ openai.txt / openai_uri.txt / openai.json   # OpenAI-verified group
    鈹溾攢鈹€ feed.txt / feed.json                         # OpenAI client feed (<=100)
    鈹溾攢鈹€ type/{kind}.json|.txt  # residential / datacenter / mobile / unknown
    鈹溾攢鈹€ type/{kind}/{proto}.json|.txt
    鈹溾攢鈹€ country/{CC}.json|.txt
    鈹溾攢鈹€ country/{CC}/{proto}.txt
    鈹溾攢鈹€ country/{CC}/{kind}.txt
    鈹溾攢鈹€ country/{CC}/{proto}/{kind}.txt   # the fine-grained matrix leaf
    鈹溾攢鈹€ anonymity/{level}.txt
    鈹溾攢鈹€ pools.json             # all 16 pool manifests
    鈹溾攢鈹€ pools/{NN}.json        # pool metadata
    鈹溾攢鈹€ pools/{NN}/all.txt     # protocol://ip:port
    鈹溾攢鈹€ pools/{NN}/{proto}.txt
    鈹溾攢鈹€ pools/{NN}/{kind}.txt
    鈹溾攢鈹€ pools/{NN}/{proto}/{kind}.txt
    鈹溾攢鈹€ top.json               # 100 fastest
    鈹溾攢鈹€ random.json            # 200 random
    鈹溾攢鈹€ countries.json
    鈹溾攢鈹€ sources.json
    鈹斺攢鈹€ schema.json
```

`docs/` is generated and deployed as a Pages artifact; it is intentionally
git-ignored to keep the repository small.

## API examples

```bash
BASE="https://ip.ooyyh.cc.cd"

# whole pool
curl -s "$BASE/api/v1/all.txt"

# HTTP / SOCKS5 only
curl -s "$BASE/api/v1/http.txt"
curl -s "$BASE/api/v1/socks5.txt"

# country + type
curl -s "$BASE/api/v1/country/US/residential.txt"
curl -s "$BASE/api/v1/country/DE/datacenter.txt"
curl -s "$BASE/api/v1/type/mobile.txt"

# the fine-grained combo: HTTP 路 United States 路 residential
curl -s "$BASE/api/v1/country/US/http/residential.txt"
# SOCKS5 路 Germany 路 datacenter
curl -s "$BASE/api/v1/country/DE/socks5/datacenter.txt"

# routed pool (replace 07 with your pool)
curl -s "$BASE/api/v1/pools/07/all.txt"
curl -s "$BASE/api/v1/pools/07/http/residential.txt"
curl -s "$BASE/api/v1/pools/07.json"
```

The UI builder writes the same path. Facet counts for building are in
`api/v1/catalog.json`; the full path template list is in `api/v1/schema.json`.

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
  "username": "",
  "password": "",
  "verdict": "ok",
  "ok_count": 3,
  "fail_streak": 0,
  "real_ok": true,
  "real_status": "401",
  "real_checked": "2026-12-04T12:00:05Z",
  "real_tls": true,
  "web_tls": true,
  "usable": true,
  "openai_ok": true,
  "pool": 7,
  "sources": ["TheSpeedX HTTP", "proxifly HTTP", "direct-real-target"]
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

- Same client IP 鈫?same pool (stable across runs).
- Different client IPs 鈫?different pools (spread across shards).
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
| `GET /pool/07/socks5.txt` | protocol file |
| `GET /pool/07/http/residential.txt` | matrix leaf for pool 07 |
| `GET /proxy?country=US&type=residential&protocol=http&anonymity=elite&speed=fast&limit=20` | random filtered proxies |
| `GET /health` | health check |

## FOFA seed catalog

`data/seeds/` is generated from the FOFA intelligence pack by
`tools/build_fofa_seeds.py`:

| File | Contents |
|---|---|
| `fofa_endpoints.json` | Verified / candidate data endpoints (proxy-scraper.de, skuuy, hotproxylist, pool APIs, 鈥? |
| `fofa_pool_hosts.json` | Self-hosted ProxyPool / Proxy Manager hosts discovered by FOFA |
| `fofa_providers.json` | Provider pages, rotated daily (150 per run) |
| `fofa_api_catalog.json` | Proxy API / TXT candidates extracted from provider pages |
| `fofa_subscriptions.json` | Clash/V2Ray subscription endpoints (catalog only) |
| `fofa_sample_proxies.json` | Concrete `ip:port` samples returned by FOFA probes |

Regenerate:

```bash
python tools/build_fofa_seeds.py --fofa-dir "D:/Project2/fofa_pack/08_FOFA_鑷儴缃叉儏鎶?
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

`.github/workflows/pool-update.yml`:

- Runs hourly (`30 * * * *`) and on manual dispatch.
- Restores `data/geo_cache.json` + `data/last_alive.json` from `actions/cache`.
- Scrapes, validates, enriches, exports, commits `README.md` + `data/state.json`.
- Uploads `docs/` as a Pages artifact and deploys it.
- Manual inputs: candidate/alive/geo caps, provider sample size, skip geo.

### If the schedule never fires

GitHub's scheduler can silently never trigger `schedule` events for some
accounts/repositories (verified here across several repos: zero `schedule` runs
while `push` and `workflow_dispatch` work). Repo-side fixes to try:

1. Rename the workflow file or change the cron line to force re-registration.
2. Disable then enable the workflow via the Actions API.

If that still yields zero runs, use the external dispatcher in
`worker/cron-dispatch.js` (Cloudflare Worker cron):

```bash
cd worker
npx wrangler deploy --config wrangler-cron.toml
npx wrangler secret put GITHUB_TOKEN --config wrangler-cron.toml
```

Create a fine-grained PAT for this repository with **Actions: Read and write**
and **Contents: Read**. The Worker triggers `workflow_dispatch` hourly at `:17`.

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
max_alive: 0  # unlimited
max_per_source: 5000

geo:
  enabled: true
  cache_ttl_days: 7
  batch_size: 100
  max_per_run: 6000

check_https: true
use_nonce: true
drop_transparent: true
max_fail: 3

real_target_probe: true
real_target_urls:
  - "https://api.openai.com/v1/models"
real_target_ok_statuses: [200, 401]
real_target_timeout: 10
real_target_concurrency: 80
real_target_limit: 0
real_target_fresh_hours: 6
real_target_engine: curl     # curl | aiohttp | auto
upstream_proxy: ""           # curl --preproxy (or env PSPM_UPSTREAM_PROXY)
require_usability: true      # keep HTTPS normal-web usable OR OpenAI verified; OpenAI is a separate group

direct_ingest: true
direct_sources:
  - "ProxyScrape v4 SOCKS5"
  - "monosans SOCKS5"
  - "ProxyScrape v4 HTTP"
  - "hideip.me HTTP"
  - "monosans HTTP"
  - "roosterkid HTTPS"
direct_limit: 1200
direct_concurrency: 80

webshare_key: ""
static_proxies: []
feed_limit: 100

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

- **Public:** ProxyScrape v2/v4 (`protocolipport` format), ProxyScraper.com/.de,
  ProxyList.download, OpenProxyList, ProxySpace, spys.me, free-proxy-list.net,
  sslproxies.org, socks-proxy.net, hotproxylist.info, rapidproxylist.org,
  proxifly (raw all/protocols), TheSpeedX, monosans, ShiftyTR, clarketm,
  proxmint, Dahono, iplocate, hideip.me, mmpx12, prxchk, roosterkid, jetkai,
  GeoNode, HProxy, litport, ProxyNest, Skuuy and more.
- **proxy-pool curated set:** every source URL from yuripu1997/proxy-pool is
  registered (proxifly, TheSpeedX x3, monosans x3, vakhov, hideip.me,
  roosterkid, ProxyScrape v4 http/socks4/socks5, proxifly socks5/http). Sources
  carry a measured-yield `priority` (ProxyScrape SOCKS5 29, monosans SOCKS5 27,
  hideip.me 23, ...) and are queued highest-yield first.
- **Webshare (optional):** set `webshare_key` to pull the 10 authenticated
  free-tier proxies from the official API.
- **Static:** `static_proxies` (e.g. a local Clash `http://127.0.0.1:7890`) are
  never trimmed or evicted, even if the candidate cap is hit.
- **FOFA:** verified data endpoints, ProxyPool managers, provider pages and
  API/TXT candidates.

## Notes

- Free proxies are volatile. Every snapshot is validated at scrape time, but
  uptime between runs is not guaranteed.
- Geo lookups use ip-api鈥檚 free batch endpoint; the cache keeps repeat runs fast.
- `docs/` is a build artifact; edit `web/` for the site shell and `src/` for the
  pipeline.
- Authenticated proxies (Webshare or `static_proxies` with credentials) are
  exported with `username`/`password` in JSON and `user:pass@host:port` in TXT
  so clients can use them. Keep exports containing credentials private.
- Secrets stay out of `config.yaml`: `WEBSHARE_KEY` supplies `webshare_key`,
  and `PSPM_UPSTREAM_PROXY` supplies `upstream_proxy` (used both as the source
  fetcher proxy and the real-target curl `--preproxy`).

## License

MIT 漏 2026 ooyyh



