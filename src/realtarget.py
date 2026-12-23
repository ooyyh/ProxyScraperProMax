"""Real-target probe ported from yuripu1997/proxy-pool.

Public echo judges (httpbin / checkip) produce false negatives for many SOCKS
proxies. Probing the real upstream the pool is meant to serve — by default
``https://api.openai.com/v1/models`` — fixes that: HTTP 200/401 means the proxy
is actually usable, 403 means Cloudflare blocked the proxy, 000 means no route.

Two entry points:
  * :func:`probe_real_targets` — annotate already-alive proxies with
    ``real_ok`` / ``real_status`` / ``real_checked`` (6h freshness window);
  * :func:`probe_direct_candidates` — direct ingest: probe fresh candidates
    from high-yield sources straight through the real target and admit the
    survivors without an echo-judge pass.
"""
from __future__ import annotations

import asyncio
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import aiohttp
from aiohttp import ClientTimeout, TCPConnector

from .config import Config
from .models import Proxy

USER_AGENT = "ProxyScraperProMax/2.1 (+https://github.com/ooyyh/ProxyScraperProMax)"
TIME_FMT = "%Y-%m-%dT%H:%M:%SZ"


def _now() -> str:
    return datetime.now(timezone.utc).strftime(TIME_FMT)


def is_fresh(proxy: Proxy, hours: int) -> bool:
    if hours <= 0 or proxy.real_ok is None or not proxy.real_checked:
        return False
    try:
        checked = datetime.strptime(proxy.real_checked, TIME_FMT).replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return datetime.now(timezone.utc) - checked < timedelta(hours=hours)


async def _probe_http(
    session: aiohttp.ClientSession, proxy: Proxy, url: str, timeout: float
) -> tuple[str, float]:
    started = time.monotonic()
    try:
        async with session.get(
            url,
            proxy=proxy.proxy_url,
            timeout=ClientTimeout(total=timeout),
            headers={"User-Agent": USER_AGENT},
            allow_redirects=False,
        ) as response:
            status = str(response.status)
            return status, (time.monotonic() - started) * 1000
    except Exception:
        return "000", 0.0


async def _probe_socks(proxy: Proxy, url: str, timeout: float) -> tuple[str, float]:
    try:
        from aiohttp_socks import ProxyConnector, ProxyType
    except ImportError:
        return "000", 0.0
    started = time.monotonic()
    proxy_type = ProxyType.SOCKS4 if proxy.protocol == "socks4" else ProxyType.SOCKS5
    connector = ProxyConnector(
        proxy_type=proxy_type, host=proxy.ip, port=proxy.port, rdns=True,
        username=proxy.username or None, password=proxy.password or None,
    )
    try:
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.get(
                url, timeout=ClientTimeout(total=timeout),
                headers={"User-Agent": USER_AGENT}, allow_redirects=False,
            ) as response:
                return str(response.status), (time.monotonic() - started) * 1000
    except Exception:
        return "000", 0.0


async def _probe_proxy(
    cfg: Config, proxy: Proxy, session: aiohttp.ClientSession | None, timeout: float
) -> tuple[str, float, str]:
    """Try configured real-target URLs in order; the first HTTP status wins."""
    for url in cfg.real_target_urls:
        if proxy.protocol in ("socks4", "socks5"):
            status, latency = await _probe_socks(proxy, url, timeout)
        elif session is not None:
            status, latency = await _probe_http(session, proxy, url, timeout)
        else:
            continue
        if status != "000":
            return status, latency, url
    return "000", 0.0, ""


def _ok_statuses(cfg: Config) -> set[int]:
    out: set[int] = set()
    for value in cfg.real_target_ok_statuses:
        try:
            out.add(int(value))
        except (TypeError, ValueError):
            continue
    return out


def _apply_probe(proxy: Proxy, status: str, latency: float, url: str, ok_statuses: set[int], now: str, mark_alive: bool) -> bool:
    good = status.isdigit() and int(status) in ok_statuses
    proxy.real_ok = bool(good)
    proxy.real_status = status
    proxy.real_checked = now
    if good:
        if latency > 0 and (proxy.speed_ms <= 0 or mark_alive):
            proxy.speed_ms = latency
        if mark_alive:
            proxy.is_alive = True
            proxy.verdict = "ok"
            proxy.last_checked = now
            proxy.ok_count += 1
            proxy.fail_streak = 0
            proxy.anonymity = "unknown"
            if "direct-real-target" not in proxy.sources:
                proxy.sources.append("direct-real-target")
            # Reaching an HTTPS real target through an HTTP proxy proves the
            # CONNECT+TLS path works, so https_capable is justified.
            if proxy.protocol in ("http", "https") and url.lower().startswith("https://"):
                proxy.https_capable = True
    elif mark_alive:
        proxy.is_alive = False
    return good


async def probe_real_targets(proxies: list[Proxy], cfg: Config, force: bool = False) -> dict:
    """Probe alive proxies against the real target and annotate them."""
    ok_statuses = _ok_statuses(cfg)
    candidates: list[Proxy] = []
    skipped_fresh = 0
    for proxy in proxies:
        if not proxy.is_alive:
            continue
        if not force and is_fresh(proxy, cfg.real_target_fresh_hours):
            skipped_fresh += 1
            continue
        candidates.append(proxy)
    candidates.sort(key=lambda p: (p.speed_ms if p.speed_ms > 0 else float("inf"), p.address))
    if cfg.real_target_limit > 0:
        candidates = candidates[:cfg.real_target_limit]

    stats = {"probed": 0, "ok": 0, "failed": 0, "skipped_fresh": skipped_fresh, "statuses": {}}
    if not candidates or not cfg.real_target_urls:
        return stats

    sem = asyncio.Semaphore(max(1, cfg.real_target_concurrency))
    now = _now()
    statuses: Counter = Counter()

    async def one(proxy: Proxy, session: aiohttp.ClientSession) -> None:
        async with sem:
            status, latency, url = await _probe_proxy(cfg, proxy, session, cfg.real_target_timeout)
        good = _apply_probe(proxy, status, latency, url, ok_statuses, now, mark_alive=False)
        statuses[status] += 1
        stats["probed"] += 1
        stats["ok" if good else "failed"] += 1

    connector = TCPConnector(limit=max(1, cfg.real_target_concurrency))
    async with aiohttp.ClientSession(connector=connector) as session:
        await asyncio.gather(*(one(proxy, session) for proxy in candidates))
    stats["statuses"] = dict(statuses)
    return stats


async def probe_direct_candidates(proxies: list[Proxy], cfg: Config) -> tuple[list[Proxy], dict]:
    """Direct ingest: admit candidates that answer 200/401 on the real target."""
    ok_statuses = _ok_statuses(cfg)
    stats = {"tested": 0, "added": 0, "statuses": {}}
    if not proxies or not cfg.real_target_urls:
        return [], stats
    if cfg.direct_limit > 0:
        proxies = proxies[:cfg.direct_limit]

    sem = asyncio.Semaphore(max(1, cfg.direct_concurrency))
    now = _now()
    statuses: Counter = Counter()
    accepted: list[Proxy] = []

    async def one(proxy: Proxy, session: aiohttp.ClientSession) -> None:
        async with sem:
            status, latency, url = await _probe_proxy(cfg, proxy, session, cfg.real_target_timeout)
        statuses[status] += 1
        stats["tested"] += 1
        if _apply_probe(proxy, status, latency, url, ok_statuses, now, mark_alive=True):
            accepted.append(proxy)
            stats["added"] += 1

    connector = TCPConnector(limit=max(1, cfg.direct_concurrency))
    async with aiohttp.ClientSession(connector=connector) as session:
        await asyncio.gather(*(one(proxy, session) for proxy in proxies))
    stats["statuses"] = dict(statuses)
    accepted.sort(key=lambda p: (p.speed_ms if p.speed_ms > 0 else float("inf"), p.address))
    return accepted, stats
