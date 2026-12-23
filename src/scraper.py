"""Async multi-source scraper with tolerant text / JSON / HTML parsers."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import random
import re
import time
from dataclasses import dataclass
from typing import Any, Iterable

import aiohttp
from aiohttp import ClientTimeout, TCPConnector

from .config import Config
from .models import Proxy
from .network import read_bounded
from .sources import Source


PROXY_RE = re.compile(
    r"(?:(?P<proto>https?|socks[45])://)?"
    r"(?P<ip>(?:\d{1,3}\.){3}\d{1,3})"
    r"[:\s]+"
    r"(?P<port>\d{2,5})",
    re.I,
)

TD_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.I | re.S)
TR_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.I | re.S)
TAG_RE = re.compile(r"<[^>]+>")

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
]


@dataclass
class SourceResult:
    source: Source
    status: int = 0
    bytes_read: int = 0
    parsed: int = 0
    error: str = ""
    ok: bool = False
    truncated: bool = False


def is_public_ip(value: str) -> bool:
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return False
    return addr.version == 4 and addr.is_global


def normalize_protocol(value: Any, default: str = "http") -> list[str]:
    """Normalize a protocol value into a list of supported protocol names."""
    if value is None:
        return [default]
    if isinstance(value, (list, tuple, set)):
        out: list[str] = []
        for item in value:
            out.extend(normalize_protocol(item, default))
        return list(dict.fromkeys(out)) or [default]

    text = str(value).lower()
    return list(dict.fromkeys(re.findall(r"socks[45]|https?", text))) or [default]


def _first(obj: dict, keys: Iterable[str]) -> Any:
    for key in keys:
        if key in obj and obj[key] not in (None, ""):
            return obj[key]
    return None


def _merged_meta(obj: dict) -> dict:
    merged: dict[str, Any] = {}
    for key in ("ip_data", "geolocation", "connection", "asn_info", "location"):
        nested = obj.get(key)
        if isinstance(nested, dict):
            merged.update(nested)
    merged.update(obj)
    return merged


def _parse_asn(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    if text.upper().startswith("AS"):
        return text.upper().split()[0]
    if text.isdigit():
        return "AS" + text
    return text


def _meta_from_obj(obj: dict) -> dict:
    meta = _merged_meta(obj)

    raw_country = _first(meta, ["countryCode", "country_code", "countryCode2", "geoCountry", "country"])
    country_code = ""
    country_name = ""
    if raw_country:
        value = str(raw_country).strip()
        if len(value) == 2 and value.isalpha():
            country_code = value.upper()
        else:
            country_name = value

    explicit_name = _first(meta, ["country_name", "countryName", "geoCountryName"])
    if explicit_name:
        country_name = str(explicit_name)
    elif not country_name:
        raw_name = meta.get("country")
        if raw_name:
            value = str(raw_name).strip()
            if not (len(value) == 2 and value.isalpha()):
                country_name = value

    raw_asn = _first(meta, ["asn", "as_number", "asNumber"])
    asname = _first(meta, ["asname", "as_name", "asnName"])
    org = _first(meta, ["org", "organization", "asn_org", "asnOrgName", "as_org"])
    isp = _first(meta, ["isp", "isp_name", "asnOrgName"])

    hosting = _first(meta, ["hosting", "is_datacenter", "datacenter", "is_hosting"])
    if hosting is not None:
        hosting = bool(hosting)

    mobile = _first(meta, ["mobile", "is_mobile"])
    if mobile is not None:
        mobile = bool(mobile)

    anonymity = _first(meta, ["anonymity", "anonymityLevel", "anonymity_level"])
    latency = _first(meta, ["latency", "latencyMs", "latency_ms", "responseTimeMs", "response_time", "speed"])
    city = _first(meta, ["city", "geoCity", "regionName"])
    username = _first(meta, ["username", "user", "proxy_username"])
    password = _first(meta, ["password", "pass", "proxy_password"])

    try:
        latency_value = float(latency) if latency is not None else 0.0
    except (TypeError, ValueError):
        latency_value = 0.0

    return {
        "meta_country_code": country_code,
        "meta_country": country_name,
        "meta_city": str(city or ""),
        "meta_org": str(org or ""),
        "meta_isp": str(isp or ""),
        "meta_asn": _parse_asn(raw_asn),
        "asname": str(asname or ""),
        "hosting": hosting,
        "mobile": bool(mobile),
        "anonymity": str(anonymity or "unknown").lower(),
        "latency": latency_value,
        "username": str(username or ""),
        "password": str(password or ""),
    }


def _apply_meta(proxy: Proxy, meta: dict) -> None:
    proxy.meta_country_code = proxy.meta_country_code or meta.get("meta_country_code", "")
    proxy.meta_country = proxy.meta_country or meta.get("meta_country", "")
    proxy.meta_city = proxy.meta_city or meta.get("meta_city", "")
    proxy.meta_org = proxy.meta_org or meta.get("meta_org", "")
    proxy.meta_isp = proxy.meta_isp or meta.get("meta_isp", "")
    proxy.meta_asn = proxy.meta_asn or meta.get("meta_asn", "")
    proxy.asname = proxy.asname or meta.get("asname", "")
    proxy.username = proxy.username or meta.get("username", "")
    proxy.password = proxy.password or meta.get("password", "")
    if proxy.hosting is None and meta.get("hosting") is not None:
        proxy.hosting = meta["hosting"]
    if not proxy.mobile and meta.get("mobile"):
        proxy.mobile = True
    if proxy.anonymity == "unknown" and meta.get("anonymity") not in (None, "", "unknown"):
        proxy.anonymity = meta["anonymity"]
    if not proxy.speed_ms and meta.get("latency", 0) > 0:
        proxy.speed_ms = float(meta["latency"])


def _make_proxy(
    ip: str,
    port: int,
    protocols: list[str],
    source: Source,
    meta: dict | None = None,
    default_protocol: str = "http",
) -> list[Proxy]:
    if not is_public_ip(ip) or not (1 <= port <= 65535):
        return []
    out: list[Proxy] = []
    for proto in protocols:
        if proto not in ("http", "https", "socks4", "socks5"):
            proto = default_protocol
        proxy = Proxy(ip=ip, port=port, protocol=proto, source=source.name)
        proxy.sources = [source.name]
        if meta:
            _apply_meta(proxy, meta)
        out.append(proxy)
    return out


def parse_text(text: str, source: Source, max_count: int) -> list[Proxy]:
    default_proto = source.protocol if source.protocol in ("http", "https", "socks4", "socks5") else "http"
    out: list[Proxy] = []
    seen: set[tuple[str, int, str]] = set()

    for match in PROXY_RE.finditer(text):
        ip = match.group("ip")
        try:
            port = int(match.group("port"))
        except ValueError:
            continue
        prefix = (match.group("proto") or "").lower()
        protocols = normalize_protocol(prefix, default_proto) if prefix else [default_proto]

        for proxy in _make_proxy(ip, port, protocols, source, default_protocol=default_proto):
            key = proxy.key
            if key in seen:
                continue
            seen.add(key)
            out.append(proxy)
            if len(out) >= max_count:
                return out
    return out


def parse_html(text: str, source: Source, max_count: int) -> list[Proxy]:
    out = parse_text(text, source, max_count)
    seen = {p.key for p in out}
    default_proto = source.protocol if source.protocol in ("http", "https", "socks4", "socks5") else "http"

    for row in TR_RE.finditer(text):
        cells = [TAG_RE.sub(" ", cell).strip() for cell in TD_RE.findall(row.group(1))]
        if len(cells) < 2:
            continue
        ip_match = re.fullmatch(r"\s*((?:\d{1,3}\.){3}\d{1,3})\s*", cells[0])
        port_match = re.fullmatch(r"\s*(\d{2,5})\s*", cells[1])
        if not ip_match or not port_match:
            continue
        ip = ip_match.group(1)
        port = int(port_match.group(1))
        for proxy in _make_proxy(ip, port, [default_proto], source, default_protocol=default_proto):
            if proxy.key in seen:
                continue
            seen.add(proxy.key)
            out.append(proxy)
            if len(out) >= max_count:
                return out
    return out


def _walk_json(obj: Any, source: Source, max_count: int, out: list[Proxy], seen: set) -> None:
    if len(out) >= max_count:
        return
    if isinstance(obj, dict):
        # Webshare/API records explicitly flag invalid entries.
        if obj.get("valid") is False:
            return
        ip = _first(obj, ["ip", "host", "server", "ipAddress", "proxy_host", "proxy_address", "address"])
        port = _first(obj, ["port", "proxy_port", "portNumber"])

        # Strings such as "proxy": "http://1.2.3.4:8080"
        proxy_string = obj.get("proxy")
        if isinstance(proxy_string, str) and ip is None:
            match = PROXY_RE.search(proxy_string)
            if match:
                ip = match.group("ip")
                port = match.group("port")

        if ip and port:
            ip_text = str(ip).strip()
            try:
                port_int = int(str(port).strip())
            except ValueError:
                port_int = 0
            if is_public_ip(ip_text) and 1 <= port_int <= 65535:
                raw_protocol = _first(obj, ["protocol", "protocols", "type", "ptype", "proxy_type", "proxyType"])
                if raw_protocol is None and isinstance(proxy_string, str):
                    prefix_match = re.match(r"^(https?|socks[45])://", proxy_string, re.I)
                    raw_protocol = prefix_match.group(1) if prefix_match else None
                default_proto = source.protocol if source.protocol in ("http", "https", "socks4", "socks5") else "http"
                protocols = normalize_protocol(raw_protocol, default_proto)

                # A plain HTTP proxy with https=true also supports CONNECT.
                if obj.get("https") is True and "http" in protocols and "https" not in protocols:
                    protocols.append("https")

                meta = _meta_from_obj(obj)
                for proxy in _make_proxy(ip_text, port_int, protocols, source, meta, default_proto):
                    if proxy.key in seen:
                        continue
                    seen.add(proxy.key)
                    out.append(proxy)
                    if len(out) >= max_count:
                        return

        # Don't parse a recognized record's metadata or proxy string a second
        # time: a SOCKS record with a bare address used to become phantom HTTP.
        values = (value for value in obj.values() if isinstance(value, (dict, list))) if ip and port else obj.values()
        for value in values:
            _walk_json(value, source, max_count, out, seen)
            if len(out) >= max_count:
                return

    elif isinstance(obj, list):
        for item in obj:
            _walk_json(item, source, max_count, out, seen)
            if len(out) >= max_count:
                return

    elif isinstance(obj, str):
        # Parse bare strings (e.g. ["1.2.3.4:8080", ...])
        for match in PROXY_RE.finditer(obj):
            ip = match.group("ip")
            try:
                port = int(match.group("port"))
            except ValueError:
                continue
            prefix = (match.group("proto") or "").lower()
            default_proto = source.protocol if source.protocol in ("http", "https", "socks4", "socks5") else "http"
            protocols = normalize_protocol(prefix, default_proto) if prefix else [default_proto]
            for proxy in _make_proxy(ip, port, protocols, source, default_protocol=default_proto):
                if proxy.key in seen:
                    continue
                seen.add(proxy.key)
                out.append(proxy)
                if len(out) >= max_count:
                    return


def parse_json_like(text: str, source: Source, max_count: int) -> list[Proxy]:
    """Tolerant parser for truncated / malformed JSON arrays.

    Many free proxy APIs occasionally cut the response mid-object. Extracting
    ip/port pairs from object chunks recovers most of the list instead of
    dropping the whole source.
    """
    default_proto = source.protocol if source.protocol in ("http", "https", "socks4", "socks5") else "http"
    out: list[Proxy] = []
    seen: set[tuple[str, int, str]] = set()

    for chunk in re.split(r"\}\s*,\s*\{", text):
        ip_match = re.search(
            r'"(?:ip|host|server|ipAddress|proxy_host)"\s*:\s*"((?:\d{1,3}\.){3}\d{1,3})"',
            chunk,
        )
        port_match = re.search(r'"port"\s*:\s*"?(\d{2,5})"?', chunk)
        if not ip_match or not port_match:
            continue
        ip = ip_match.group(1)
        try:
            port = int(port_match.group(1))
        except ValueError:
            continue

        proto_match = re.search(r'"(?:protocol|ptype|type|proxy_type)"\s*:\s*"([^"]+)"', chunk)
        protocols = normalize_protocol(proto_match.group(1) if proto_match else None, default_proto)
        if re.search(r'"https"\s*:\s*true', chunk, re.I) and "http" in protocols:
            protocols.append("https")

        meta: dict = {}
        cc_match = re.search(r'"(?:countryCode|country_code|geoCountry)"\s*:\s*"([A-Za-z]{2})"', chunk)
        if cc_match:
            meta["meta_country_code"] = cc_match.group(1).upper()
        country_match = re.search(r'"country"\s*:\s*"([^"]+)"', chunk)
        if country_match:
            value = country_match.group(1)
            if len(value) == 2 and value.isalpha():
                meta["meta_country_code"] = value.upper()
            else:
                meta["meta_country"] = value
        city_match = re.search(r'"(?:city|geoCity)"\s*:\s*"([^"]+)"', chunk)
        if city_match:
            meta["meta_city"] = city_match.group(1)
        org_match = re.search(r'"(?:org|asn_org|asnOrgName|organization)"\s*:\s*"([^"]+)"', chunk)
        if org_match:
            meta["meta_org"] = org_match.group(1)
        isp_match = re.search(r'"isp"\s*:\s*"([^"]+)"', chunk)
        if isp_match:
            meta["meta_isp"] = isp_match.group(1)
        asn_match = re.search(r'"asn"\s*:\s*"?([A-Za-z0-9]+)"?', chunk)
        if asn_match:
            meta["meta_asn"] = _parse_asn(asn_match.group(1))
        anon_match = re.search(r'"(?:anonymity|anonymityLevel)"\s*:\s*"([^"]+)"', chunk)
        if anon_match:
            meta["anonymity"] = anon_match.group(1).lower()
        latency_match = re.search(
            r'"(?:latency|latencyMs|latency_ms|responseTimeMs|speed)"\s*:\s*([0-9.]+)', chunk
        )
        if latency_match:
            try:
                meta["latency"] = float(latency_match.group(1))
            except ValueError:
                pass
        hosting_match = re.search(r'"(?:hosting|is_datacenter)"\s*:\s*(true|false)', chunk, re.I)
        if hosting_match:
            meta["hosting"] = hosting_match.group(1).lower() == "true"
        mobile_match = re.search(r'"mobile"\s*:\s*(true|false)', chunk, re.I)
        if mobile_match:
            meta["mobile"] = mobile_match.group(1).lower() == "true"

        for proxy in _make_proxy(ip, port, protocols, source, meta, default_proto):
            if proxy.key in seen:
                continue
            seen.add(proxy.key)
            out.append(proxy)
            if len(out) >= max_count:
                return out
    return out


def parse_json(text: str, source: Source, max_count: int) -> list[Proxy]:
    try:
        obj = json.loads(text)
    except Exception:
        return parse_json_like(text, source, max_count)
    out: list[Proxy] = []
    _walk_json(obj, source, max_count, out, set())
    return out


def parse_body(text: str, source: Source, max_count: int, content_type: str = "") -> list[Proxy]:
    if source.parser == "json":
        return parse_json(text, source, max_count)
    if source.parser == "html":
        return parse_html(text, source, max_count)
    if source.parser == "text":
        return parse_text(text, source, max_count)

    # auto
    stripped = text.lstrip()
    if stripped.startswith(("{", "[")) or "json" in content_type.lower():
        parsed = parse_json(text, source, max_count)
        if parsed:
            return parsed
    return parse_text(text, source, max_count)


class Scraper:
    def __init__(self, cfg: Config, sources: list[Source]):
        self.cfg = cfg
        self.sources = sources
        self.max_bytes = cfg.fetch_max_bytes
        self.results: list[SourceResult] = []
        self.proxies: list[Proxy] = []

    async def _fetch_one(
        self, session: aiohttp.ClientSession, sem: asyncio.Semaphore, source: Source
    ) -> tuple[SourceResult, list[Proxy]]:
        async with sem:
            last_error = ""
            status = 0
            for attempt in range(2):
                try:
                    headers = {
                        "User-Agent": random.choice(USER_AGENTS),
                        "Accept": "*/*",
                    }
                    headers.update(source.headers)
                    timeout = ClientTimeout(total=source.timeout or self.cfg.fetch_timeout)
                    async with session.get(
                        source.url,
                        headers=headers,
                        timeout=timeout,
                        allow_redirects=True,
                        ssl=False,
                        # Optional local upstream proxy (e.g. Clash) lets the
                        # scraper reach sources blocked on the host network.
                        proxy=(self.cfg.upstream_proxy or None),
                    ) as resp:
                        raw, truncated = await read_bounded(resp.content, self.max_bytes)
                        status = resp.status
                        content_type = resp.headers.get("Content-Type", "")
                        if status < 200 or status >= 300:
                            last_error = f"HTTP {status}"
                            if status in (400, 401, 403, 404, 410, 429):
                                break
                            continue

                        charset = resp.charset or "utf-8"
                        try:
                            text = raw.decode(charset, errors="replace")
                        except LookupError:
                            text = raw.decode("utf-8", errors="replace")

                        try:
                            parsed = parse_body(text, source, self.cfg.max_per_source, content_type)
                        except Exception as exc:  # noqa: BLE001
                            return SourceResult(
                                source=source,
                                status=status,
                                bytes_read=len(raw),
                                error=f"parse: {str(exc)[:120]}",
                                ok=False,
                            ), []
                        return SourceResult(
                            source=source,
                            status=status,
                            bytes_read=len(raw),
                            parsed=len(parsed),
                            ok=True,
                            truncated=truncated,
                        ), parsed
                except Exception as exc:  # noqa: BLE001
                    last_error = f"{type(exc).__name__}: {exc}"[:160]
                    if attempt == 0:
                        await asyncio.sleep(0.6)
            return SourceResult(source=source, status=status, error=last_error or "failed", ok=False), []

    async def run(self) -> tuple[list[Proxy], list[SourceResult]]:
        if not self.sources:
            return [], []

        connector = TCPConnector(limit=self.cfg.fetch_concurrency, ssl=False)
        timeout = ClientTimeout(total=self.cfg.fetch_timeout)
        sem = asyncio.Semaphore(self.cfg.fetch_concurrency)
        started = time.monotonic()

        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            tasks = [asyncio.create_task(self._fetch_one(session, sem, src)) for src in self.sources]
            done = 0
            total_parsed = 0
            ok_count = 0
            failed_count = 0

            for future in asyncio.as_completed(tasks):
                result, parsed = await future
                self.results.append(result)
                self.proxies.extend(parsed)
                done += 1
                total_parsed += len(parsed)
                if result.ok:
                    ok_count += 1
                else:
                    failed_count += 1
                if done % 100 == 0 or done == len(tasks):
                    elapsed = time.monotonic() - started
                    print(
                        f"[fetch] {done}/{len(tasks)} sources | parsed={total_parsed:,} | "
                        f"ok={ok_count} failed={failed_count} | {elapsed:.0f}s",
                        flush=True,
                    )

        return self.proxies, self.results
