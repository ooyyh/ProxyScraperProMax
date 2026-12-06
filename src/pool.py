"""Deterministic proxy-to-pool and client-to-pool routing."""

from __future__ import annotations

from .models import Proxy


def fnv1a(value: str) -> int:
    """32-bit FNV-1a hash, matching the browser-side router in web/assets/pool.js."""
    h = 2166136261
    for byte in str(value).encode("utf-8"):
        h ^= byte
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def pool_for(value: str, count: int) -> int:
    if count <= 0:
        return 0
    return fnv1a(value) % count


def assign_pools(proxies: list[Proxy], count: int) -> None:
    for proxy in proxies:
        proxy.pool = pool_for(proxy.address, count)


def pool_stats(proxies: list[Proxy], count: int) -> list[dict]:
    pools = [
        {
            "id": i,
            "pad": f"{i:02d}",
            "total": 0,
            "residential": 0,
            "datacenter": 0,
            "mobile": 0,
            "unknown": 0,
            "http": 0,
            "https": 0,
            "socks4": 0,
            "socks5": 0,
            "countries": {},
            "sample": [],
        }
        for i in range(count)
    ]
    for proxy in proxies:
        bucket = pools[proxy.pool]
        bucket["total"] += 1
        bucket[proxy.kind] = bucket.get(proxy.kind, 0) + 1
        if proxy.protocol != "https":
            bucket[proxy.protocol] = bucket.get(proxy.protocol, 0) + 1
        if proxy.https_capable:
            bucket["https"] += 1
        bucket["countries"][proxy.country_code] = bucket["countries"].get(proxy.country_code, 0) + 1
        if len(bucket["sample"]) < 5:
            bucket["sample"].append(proxy.address)
    return pools
