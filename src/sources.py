"""Source registry: public lists + FOFA-derived endpoints, pool managers and pages."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .config import Config


@dataclass
class Source:
    name: str
    url: str
    protocol: str = "auto"
    parser: str = "text"          # text | json | html | auto
    origin: str = "public"
    note: str = ""
    headers: dict = field(default_factory=dict)
    timeout: int | None = None
    priority: int = 0             # measured yield hint (higher = better)


# ---------------------------------------------------------------------------
# Public sources
# ---------------------------------------------------------------------------

PUBLIC_SOURCES: list[Source] = [
    # --- proxy-pool curated high-yield set (yuripu1997/proxy-pool) ---------
    # proxy_format=protocolipport keeps the scheme on every line, so records
    # are not mislabelled when a feed mixes protocols.
    Source("ProxyScrape v4 SOCKS5", "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=socks5&proxy_format=protocolipport&format=text", "socks5", "text", "public", note="proxy-pool curated, measured yield 26-29%"),
    Source("ProxyScrape v4 HTTP", "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=http&proxy_format=protocolipport&format=text", "http", "text", "public", note="proxy-pool curated, measured yield ~12%"),
    Source("ProxyScrape v4 SOCKS4", "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=socks4&proxy_format=protocolipport&format=text", "socks4", "text", "public", note="proxy-pool curated"),
    Source("proxifly raw all", "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/all/data.txt", "http", "text", "public", note="proxy-pool curated source: proxifly"),
    Source("proxifly raw SOCKS5", "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/socks5/data.txt", "socks5", "text", "public", note="proxy-pool curated source: proxifly_s5"),
    Source("proxifly raw HTTP", "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt", "http", "text", "public", note="proxy-pool curated source: proxifly_http"),

    # --- aggregator APIs ---------------------------------------------------
    Source("ProxyScrape v2 HTTP", "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=http&timeout=10000&country=all&ssl=all&anonymity=all", "http", "text", "public"),
    Source("ProxyScrape v2 SOCKS4", "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks4&timeout=10000&country=all", "socks4", "text", "public"),
    Source("ProxyScrape v2 SOCKS5", "https://api.proxyscrape.com/v2/?request=displayproxies&protocol=socks5&timeout=10000&country=all", "socks5", "text", "public"),
    Source("ProxyScraper.com HTTP", "https://api.proxyscraper.com/v1/http.txt", "http", "text", "public"),
    Source("ProxyScraper.com SOCKS5", "https://api.proxyscraper.com/v1/socks5.txt", "socks5", "text", "public"),
    Source("ProxyScraper.de all", "https://proxy-scraper.de/all.txt", "auto", "text", "public"),
    Source("ProxyScraper.de HTTP", "https://proxy-scraper.de/http.txt", "http", "text", "public"),
    Source("ProxyScraper.de SOCKS4", "https://proxy-scraper.de/socks4.txt", "socks4", "text", "public"),
    Source("ProxyScraper.de SOCKS5", "https://proxy-scraper.de/socks5.txt", "socks5", "text", "public"),
    Source("ProxyScraper.de JSON", "https://proxy-scraper.de/proxies.json", "auto", "json", "public"),
    Source("FreeProxyHub", "https://freeproxyhub.net/api/v1/proxies?protocol=all&format=txt&limit=1000", "auto", "text", "public"),
    Source("Proxora", "https://api.proxora.io/api/tools/free-proxies?per_page=500&format=txt", "auto", "text", "public"),
    Source("ProxyList.download HTTP", "https://www.proxy-list.download/api/v1/get?type=http", "http", "text", "public"),
    Source("ProxyList.download HTTPS", "https://www.proxy-list.download/api/v1/get?type=https", "https", "text", "public"),
    Source("ProxyList.download SOCKS4", "https://www.proxy-list.download/api/v1/get?type=socks4", "socks4", "text", "public"),
    Source("ProxyList.download SOCKS5", "https://www.proxy-list.download/api/v1/get?type=socks5", "socks5", "text", "public"),
    Source("OpenProxyList HTTP", "https://api.openproxylist.xyz/http.txt", "http", "text", "public"),
    Source("OpenProxyList SOCKS4", "https://api.openproxylist.xyz/socks4.txt", "socks4", "text", "public"),
    Source("OpenProxyList SOCKS5", "https://api.openproxylist.xyz/socks5.txt", "socks5", "text", "public"),
    Source("ProxySpace HTTP", "https://proxyspace.pro/http.txt", "http", "text", "public"),
    Source("ProxySpace SOCKS4", "https://proxyspace.pro/socks4.txt", "socks4", "text", "public"),
    Source("ProxySpace SOCKS5", "https://proxyspace.pro/socks5.txt", "socks5", "text", "public"),
    Source("spys.me HTTP", "https://spys.me/proxy.txt", "http", "text", "public"),
    Source("spys.me SOCKS", "https://spys.me/socks.txt", "socks5", "text", "public"),

    # --- HTML list pages ---------------------------------------------------
    Source("free-proxy-list.net", "https://free-proxy-list.net/", "http", "html", "public"),
    Source("sslproxies.org", "https://www.sslproxies.org/", "https", "html", "public"),
    Source("socks-proxy.net", "https://www.socks-proxy.net/", "socks5", "html", "public"),
    Source("hotproxylist.info", "https://hotproxylist.info/", "auto", "html", "public"),
    Source("rapidproxylist.org", "https://rapidproxylist.org/", "auto", "html", "public"),

    # --- GitHub raw lists --------------------------------------------------
    Source("TheSpeedX HTTP", "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt", "http", "text", "public"),
    Source("TheSpeedX SOCKS4", "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt", "socks4", "text", "public"),
    Source("TheSpeedX SOCKS5", "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt", "socks5", "text", "public"),
    Source("ShiftyTR HTTP", "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt", "http", "text", "public"),
    Source("ShiftyTR HTTPS", "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/https.txt", "https", "text", "public"),
    Source("ShiftyTR SOCKS4", "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/socks4.txt", "socks4", "text", "public"),
    Source("ShiftyTR SOCKS5", "https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/socks5.txt", "socks5", "text", "public"),
    Source("monosans HTTP", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt", "http", "text", "public"),
    Source("monosans SOCKS4", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4.txt", "socks4", "text", "public"),
    Source("monosans SOCKS5", "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt", "socks5", "text", "public"),
    Source("clarketm HTTP", "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt", "http", "text", "public"),
    Source("proxifly HTTP", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/http/data.txt", "http", "text", "public"),
    Source("proxifly SOCKS4", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/socks4/data.txt", "socks4", "text", "public"),
    Source("proxifly SOCKS5", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/socks5/data.txt", "socks5", "text", "public"),
    Source("proxifly all", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/all/data.txt", "auto", "text", "public"),
    Source("proxifly all JSON", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/all/data.json", "auto", "json", "public"),
    Source("proxmint all", "https://raw.githubusercontent.com/proxmint/free-proxy-list/main/proxies/all.txt", "auto", "text", "public"),
    Source("Dahono HTTP", "https://raw.githubusercontent.com/Dahono-com/free-proxy-list/main/proxies/http.txt", "http", "text", "public"),
    Source("Dahono SOCKS4", "https://raw.githubusercontent.com/Dahono-com/free-proxy-list/main/proxies/socks4.txt", "socks4", "text", "public"),
    Source("Dahono SOCKS5", "https://raw.githubusercontent.com/Dahono-com/free-proxy-list/main/proxies/socks5.txt", "socks5", "text", "public"),
    Source("iplocate HTTP", "https://raw.githubusercontent.com/iplocate/free-proxy-list/main/protocols/http.txt", "http", "text", "public"),
    Source("iplocate SOCKS4", "https://raw.githubusercontent.com/iplocate/free-proxy-list/main/protocols/socks4.txt", "socks4", "text", "public"),
    Source("iplocate SOCKS5", "https://raw.githubusercontent.com/iplocate/free-proxy-list/main/protocols/socks5.txt", "socks5", "text", "public"),
    Source("hookzof SOCKS5", "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt", "socks5", "text", "public"),
    Source("hideip.me HTTP", "https://raw.githubusercontent.com/zloi-user/hideip.me/main/http.txt", "http", "text", "public"),
    Source("hideip.me SOCKS4", "https://raw.githubusercontent.com/zloi-user/hideip.me/main/socks4.txt", "socks4", "text", "public"),
    Source("hideip.me SOCKS5", "https://raw.githubusercontent.com/zloi-user/hideip.me/main/socks5.txt", "socks5", "text", "public"),
    Source("mmpx12 HTTP", "https://raw.githubusercontent.com/mmpx12/proxy-list/master/http.txt", "http", "text", "public"),
    Source("mmpx12 SOCKS4", "https://raw.githubusercontent.com/mmpx12/proxy-list/master/socks4.txt", "socks4", "text", "public"),
    Source("mmpx12 SOCKS5", "https://raw.githubusercontent.com/mmpx12/proxy-list/master/socks5.txt", "socks5", "text", "public"),
    Source("prxchk HTTP", "https://raw.githubusercontent.com/prxchk/proxy-list/main/http.txt", "http", "text", "public"),
    Source("prxchk SOCKS4", "https://raw.githubusercontent.com/prxchk/proxy-list/main/socks4.txt", "socks4", "text", "public"),
    Source("prxchk SOCKS5", "https://raw.githubusercontent.com/prxchk/proxy-list/main/socks5.txt", "socks5", "text", "public"),
    Source("ALIILAPRO HTTP", "https://raw.githubusercontent.com/ALIILAPRO/Proxy/main/http.txt", "http", "text", "public"),
    Source("Anonym0usWork HTTP", "https://raw.githubusercontent.com/Anonym0usWork1221/Free-Proxies/main/proxy_files/http_proxies.txt", "http", "text", "public"),
    Source("Anonym0usWork SOCKS4", "https://raw.githubusercontent.com/Anonym0usWork1221/Free-Proxies/main/proxy_files/socks4_proxies.txt", "socks4", "text", "public"),
    Source("Anonym0usWork SOCKS5", "https://raw.githubusercontent.com/Anonym0usWork1221/Free-Proxies/main/proxy_files/socks5_proxies.txt", "socks5", "text", "public"),
    Source("vakhov HTTP", "https://raw.githubusercontent.com/vakhov/fresh-proxy-list/master/http.txt", "http", "text", "public"),
    Source("vakhov SOCKS4", "https://raw.githubusercontent.com/vakhov/fresh-proxy-list/master/socks4.txt", "socks4", "text", "public"),
    Source("vakhov SOCKS5", "https://raw.githubusercontent.com/vakhov/fresh-proxy-list/master/socks5.txt", "socks5", "text", "public"),
    Source("roosterkid HTTPS", "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt", "https", "text", "public"),
    Source("roosterkid SOCKS4", "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS4_RAW.txt", "socks4", "text", "public"),
    Source("roosterkid SOCKS5", "https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS5_RAW.txt", "socks5", "text", "public"),
    Source("B4RC0DE HTTP", "https://raw.githubusercontent.com/B4RC0DE-TM/proxy-list/main/HTTP.txt", "http", "text", "public"),
    Source("B4RC0DE SOCKS4", "https://raw.githubusercontent.com/B4RC0DE-TM/proxy-list/main/SOCKS4.txt", "socks4", "text", "public"),
    Source("B4RC0DE SOCKS5", "https://raw.githubusercontent.com/B4RC0DE-TM/proxy-list/main/SOCKS5.txt", "socks5", "text", "public"),
    Source("MuRongPIG HTTP", "https://raw.githubusercontent.com/MuRongPIG/Proxy-Master/main/http.txt", "http", "text", "public"),
    Source("MuRongPIG SOCKS4", "https://raw.githubusercontent.com/MuRongPIG/Proxy-Master/main/socks4.txt", "socks4", "text", "public"),
    Source("MuRongPIG SOCKS5", "https://raw.githubusercontent.com/MuRongPIG/Proxy-Master/main/socks5.txt", "socks5", "text", "public"),
    Source("jetkai HTTP", "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-http.txt", "http", "text", "public"),
    Source("jetkai SOCKS4", "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-socks4.txt", "socks4", "text", "public"),
    Source("jetkai SOCKS5", "https://raw.githubusercontent.com/jetkai/proxy-list/main/online-proxies/txt/proxies-socks5.txt", "socks5", "text", "public"),
    Source("sunny9577 HTTP", "https://sunny9577.github.io/proxy-scraper/proxies.txt", "http", "text", "public"),
    Source("Zaeem20 HTTP", "https://raw.githubusercontent.com/Zaeem20/FREE_PROXIES_LIST/master/http.txt", "http", "text", "public"),
    Source("Lionkings CN", "https://raw.githubusercontent.com/saisuiu/Lionkings-Http-Proxys-Proxies/main/cnfree.txt", "http", "text", "public"),

    # --- JSON APIs ---------------------------------------------------------
    Source("GeoNode page 1", "https://proxylist.geonode.com/api/proxy-list?limit=500&page=1&sort_by=lastChecked&sort_type=desc", "auto", "json", "public"),
    Source("GeoNode page 2", "https://proxylist.geonode.com/api/proxy-list?limit=500&page=2&sort_by=lastChecked&sort_type=desc", "auto", "json", "public"),
    Source("GeoNode page 3", "https://proxylist.geonode.com/api/proxy-list?limit=500&page=3&sort_by=lastChecked&sort_type=desc", "auto", "json", "public"),
    Source("GeoNode page 4", "https://proxylist.geonode.com/api/proxy-list?limit=500&page=4&sort_by=lastChecked&sort_type=desc", "auto", "json", "public"),
    Source("GeoNode page 5", "https://proxylist.geonode.com/api/proxy-list?limit=500&page=5&sort_by=lastChecked&sort_type=desc", "auto", "json", "public"),
    Source("HProxy", "https://hproxy.com/api/proxy-list?format=json&limit=10000", "auto", "json", "public"),
    Source("litport", "https://litport.net/api/free-proxy?limit=1000&sortBy=responseTimeMs_asc", "auto", "json", "public"),
    Source("ProxyNest", "https://proxynest.live/api/proxies?protocol=all&limit=500&sort=latency", "auto", "json", "public"),
    Source("Skuuy", "https://proxy.skuuy.com/api/proxies", "auto", "json", "public"),
    Source("ProxyScrape v4 JSON HTTP", "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=http&proxy_format=protocolipport&format=json", "auto", "json", "public"),
    Source("ProxyScrape v4 JSON SOCKS5", "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=socks5&proxy_format=protocolipport&format=json", "auto", "json", "public"),
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_json(path: Path, default):
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            return json.load(fh)
    except Exception:
        return default


def _day_of_year() -> int:
    return datetime.now(timezone.utc).timetuple().tm_yday


def _rotate(items: list, count: int, salt: int = 0) -> list:
    """Take a stable, day-rotating slice so every seed is exercised over time."""
    if count <= 0 or not items:
        return []
    if len(items) <= count:
        return list(items)
    start = (datetime.now(timezone.utc).timetuple().tm_yday * 37 + salt) % len(items)
    return (items + items)[start:start + count]


def _dedupe_sources(sources: list[Source]) -> list[Source]:
    seen: set[str] = set()
    out: list[Source] = []
    for src in sources:
        key = src.url.strip()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(src)
    return out


def _load_seed_list(cfg: Config, name: str) -> list[dict]:
    data = _load_json(cfg.seeds_path / name, [])
    return data if isinstance(data, list) else []


def _normalize_host(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        return value.rstrip("/")
    return "http://" + value.rstrip("/")


# ---------------------------------------------------------------------------
# Source builders
# ---------------------------------------------------------------------------

# Measured real-target yields published by yuripu1997/proxy-pool (probed
# against api.openai.com). Higher priority sources are queued first and are
# the default pool for direct ingest.
SOURCE_PRIORITY: dict[str, int] = {
    "ProxyScrape v4 SOCKS5": 29,
    "monosans SOCKS5": 27,
    "hideip.me HTTP": 23,
    "monosans HTTP": 15,
    "roosterkid HTTPS": 12,
    "ProxyScrape v4 HTTP": 12,
    "proxifly HTTP": 5,
    "proxifly raw HTTP": 5,
    "proxifly SOCKS5": 3,
    "proxifly raw SOCKS5": 3,
    "TheSpeedX SOCKS5": 3,
    "monosans SOCKS4": 2,
    "proxyscrape_s5": 29,
    "proxyscrape_http": 12,
    "proxyscrape_s4": 3,
    "hideip": 23,
    "monosans5": 27,
    "monosans_s4": 2,
    "vakhov": 5,
    "proxifly": 3,
}

# Every proxy-pool source URL is covered by the registry. Kept for tests and
# for the direct-ingest documentation.
PROXY_POOL_SOURCE_URLS: tuple[str, ...] = (
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/all/data.txt",
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt",
    "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt",
    "https://raw.githubusercontent.com/vakhov/fresh-proxy-list/master/http.txt",
    "https://raw.githubusercontent.com/zloi-user/hideip.me/main/http.txt",
    "https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt",
    "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=socks5&proxy_format=protocolipport&format=text",
    "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=http&proxy_format=protocolipport&format=text",
    "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=socks4&proxy_format=protocolipport&format=text",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/socks5/data.txt",
    "https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt",
)


def build_public_sources() -> list[Source]:
    sources = list(PUBLIC_SOURCES)
    for src in sources:
        if not src.priority:
            src.priority = SOURCE_PRIORITY.get(src.name, 1)
    # Direct publisher lists checked for HTTP 200 + parseable records on
    # 2026-12-06. Keep protocol shards separate so large SOCKS lists don't hide
    # HTTP results behind the per-source cap. Avoid renamed repository aliases.
    publishers = [
        ("ProxyScrape mirror", "ProxyScrape/free-proxy-list", "main", "proxies/protocols/{proto}/data.txt", ("http", "https", "socks4", "socks5")),
        ("ErcinDedeoglu", "ErcinDedeoglu/proxies", "main", "proxies/{proto}.txt", ("http", "https", "socks4", "socks5")),
        ("ObcbO", "ObcbO/getproxy", "master", "file/{proto}.txt", ("http", "https", "socks4", "socks5")),
        ("SevenworksDev", "SevenworksDev/proxy-list", "main", "proxies/{proto}.txt", ("http", "socks4", "socks5")),
        ("hideip.me", "zloi-user/hideip.me", "main", "{proto}.txt", ("https",)),
        ("vakhov", "vakhov/fresh-proxy-list", "master", "{proto}.txt", ("https",)),
        ("iplocate", "iplocate/free-proxy-list", "main", "protocols/{proto}.txt", ("https",)),
        ("proxifly direct", "proxifly/free-proxy-list", "main", "proxies/protocols/{proto}/data.txt", ("http", "https", "socks4", "socks5")),
        ("r00tee", "r00tee/Proxy-List", "main", "{proto}.txt", ("Socks4", "Socks5")),
    ]
    for name, repo, branch, pattern, protocols in publishers:
        for proto in protocols:
            sources.append(Source(
                f"{name} {proto.upper()}",
                f"https://raw.githubusercontent.com/{repo}/{branch}/{pattern.format(proto=proto)}",
                proto.lower(), "text", "public", note=f"Publisher: https://github.com/{repo}",
                priority=1,
            ))
    sources = _dedupe_sources(sources)
    # Highest measured yield first so `--limit-sources` gets the good sources.
    sources.sort(key=lambda s: -s.priority)
    return sources


def build_webshare_source(cfg: Config) -> list[Source]:
    """Optional Webshare API source (free tier: 10 authenticated proxies)."""
    key = (cfg.webshare_key or "").strip()
    if not key:
        return []
    return [Source(
        name="Webshare API",
        url="https://proxy.webshare.io/api/v2/proxy/list/?mode=direct&page=1&page_size=100",
        protocol="http",
        parser="json",
        origin="webshare",
        note="Webshare API v2 (requires webshare_key)",
        headers={"Authorization": f"Token {key}", "Accept": "application/json"},
        priority=20,
    )]


def parse_static_proxies(cfg: Config) -> list:
    """Parse configured fixed proxies (scheme://[user:pass@]host:port, host:port)."""
    from .models import Proxy

    out: list = []
    for raw in cfg.static_proxies or []:
        line = str(raw).strip()
        if not line:
            continue
        scheme = "http"
        if "://" in line:
            scheme, _, line = line.partition("://")
            scheme = scheme.lower()
        if scheme not in ("http", "https", "socks4", "socks5"):
            scheme = "http"
        username = password = ""
        if "@" in line:
            cred, _, line = line.rpartition("@")
            if ":" in cred:
                username, _, password = cred.partition(":")
            else:
                username = cred
        host, sep, port_text = line.rpartition(":")
        host = host.strip("[]")
        if not sep or not port_text.isdigit():
            continue
        port = int(port_text)
        if not host or not (1 <= port <= 65535):
            continue
        proxy = Proxy(ip=host, port=port, protocol=scheme, source="static",
                      sources=["static"], username=username, password=password)
        out.append(proxy)
    return out


def build_fofa_endpoint_sources(cfg: Config) -> list[Source]:
    out: list[Source] = []
    for i, item in enumerate(_load_seed_list(cfg, "fofa_endpoints.json")):
        url = (item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        proto = (item.get("protocol_hint") or "auto").lower()
        if proto not in ("http", "https", "socks4", "socks5", "auto"):
            proto = "auto"
        parser = "json" if re.search(r"\.json(\?|$)", url, re.I) else "auto"
        out.append(Source(
            name=f"FOFA endpoint #{i + 1}",
            url=url,
            protocol=proto,
            parser=parser,
            origin="fofa-endpoint",
            note=(item.get("note") or "")[:120],
        ))
    return out[: cfg.fofa_endpoint_limit]


def build_fofa_api_catalog_sources(cfg: Config) -> list[Source]:
    out: list[Source] = []
    for i, item in enumerate(_load_seed_list(cfg, "fofa_api_catalog.json")):
        url = (item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        parser = "json" if re.search(r"\.json(\?|$)", url, re.I) else "auto"
        out.append(Source(
            name=f"FOFA API catalog #{i + 1}",
            url=url,
            protocol="auto",
            parser=parser,
            origin="fofa-api",
            note=(item.get("note") or "")[:120],
        ))
    return out[: cfg.fofa_api_catalog_limit]


def build_fofa_pool_host_sources(cfg: Config) -> list[Source]:
    out: list[Source] = []
    hosts = _load_seed_list(cfg, "fofa_pool_hosts.json")[: cfg.fofa_pool_host_limit]
    paths = ["/get_all", "/all", "/api/proxies"]
    for i, item in enumerate(hosts):
        base = _normalize_host(item.get("base") or item.get("host") or "")
        if not base:
            continue
        title = (item.get("title") or "pool")[:40]
        for path in paths:
            out.append(Source(
                name=f"FOFA pool {i + 1} {title} {path}",
                url=base + path,
                protocol="auto",
                parser="auto",
                origin="fofa-pool",
                note=title,
            ))
    return out


def build_fofa_provider_sources(cfg: Config) -> list[Source]:
    items = _load_seed_list(cfg, "fofa_providers.json")
    sampled = _rotate(items, cfg.fofa_provider_sample, salt=11)
    out: list[Source] = []
    for i, item in enumerate(sampled):
        url = (item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        out.append(Source(
            name=f"FOFA provider #{i + 1}",
            url=url,
            protocol="auto",
            parser="html",
            origin="fofa-provider",
            note=(item.get("title") or "")[:80],
        ))
    return out


def build_fofa_subscription_sources(cfg: Config) -> list[Source]:
    items = _load_seed_list(cfg, "fofa_subscriptions.json")
    sampled = _rotate(items, cfg.fofa_subscription_limit, salt=23)
    out: list[Source] = []
    for i, item in enumerate(sampled):
        url = (item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        out.append(Source(
            name=f"FOFA subscription #{i + 1}",
            url=url,
            protocol="auto",
            parser="auto",
            origin="fofa-sub",
            note=(item.get("title") or "")[:80],
        ))
    return out


def build_sources(cfg: Config, limit: int | None = None) -> list[Source]:
    sources: list[Source] = []
    if cfg.sources_public:
        sources.extend(build_public_sources())
    sources.extend(build_webshare_source(cfg))
    if cfg.sources_fofa_endpoints:
        sources.extend(build_fofa_endpoint_sources(cfg))
    if cfg.sources_fofa_api_catalog:
        sources.extend(build_fofa_api_catalog_sources(cfg))
    if cfg.sources_fofa_pool_hosts:
        sources.extend(build_fofa_pool_host_sources(cfg))
    if cfg.sources_fofa_providers:
        sources.extend(build_fofa_provider_sources(cfg))
    if cfg.sources_fofa_subscriptions:
        sources.extend(build_fofa_subscription_sources(cfg))

    sources = _dedupe_sources(sources)
    if limit is not None and limit > 0:
        sources = sources[:limit]
    return sources
