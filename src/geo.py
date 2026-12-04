"""Geo enrichment and residential / datacenter / mobile classification.

Uses ip-api.com's free batch endpoint (100 IPs per request, 15 requests/min)
with a persistent on-disk cache. When a lookup is unavailable the classifier
falls back to source metadata + ASN/org keyword heuristics.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import ClientTimeout

from .classify import classify_kind
from .config import Config
from .models import Proxy

BATCH_URL = (
    "http://ip-api.com/batch?fields="
    "status,message,country,countryCode,regionName,city,isp,org,as,asname,"
    "mobile,proxy,hosting,query"
)
MAX_CACHE_ENTRIES = 40_000


def _parse_as(value: Any) -> tuple[str, str]:
    text = str(value or "").strip()
    if not text:
        return "", ""
    parts = text.split(None, 1)
    asn = parts[0] if parts and parts[0].upper().startswith("AS") else ""
    asname = parts[1] if len(parts) > 1 else ""
    return asn, asname


class GeoEnricher:
    def __init__(self, cfg: Config, cache_path: Path):
        self.cfg = cfg
        self.cache_path = cache_path
        self.cache: dict[str, dict] = {}
        self.stats = {
            "cache_hits": 0,
            "looked_up": 0,
            "failed": 0,
            "skipped": 0,
        }

    def load_cache(self) -> None:
        if not self.cache_path.exists():
            return
        try:
            with self.cache_path.open("r", encoding="utf-8", errors="replace") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self.cache = {str(k): v for k, v in data.items() if isinstance(v, dict)}
        except Exception:
            self.cache = {}

    def save_cache(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        now = time.time()
        cutoff = now - self.cfg.geo_cache_ttl_days * 86400
        kept = {
            ip: rec
            for ip, rec in self.cache.items()
            if isinstance(rec, dict) and float(rec.get("ts", 0) or 0) >= cutoff
        }
        if len(kept) > MAX_CACHE_ENTRIES:
            newest = sorted(kept.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)
            kept = dict(newest[:MAX_CACHE_ENTRIES])
        self.cache = kept
        tmp = self.cache_path.with_suffix(self.cache_path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(kept, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, self.cache_path)

    def _is_fresh(self, record: dict) -> bool:
        if record.get("status") != "success":
            return False
        ts = float(record.get("ts", 0) or 0)
        return (time.time() - ts) <= self.cfg.geo_cache_ttl_days * 86400

    async def _batch(self, session: aiohttp.ClientSession, ips: list[str]) -> list[dict]:
        for attempt in range(3):
            try:
                async with session.post(
                    BATCH_URL,
                    json=ips,
                    timeout=ClientTimeout(total=30),
                ) as resp:
                    if resp.status == 429:
                        print("[geo] rate limited, sleeping 65s", flush=True)
                        await asyncio.sleep(65)
                        continue
                    if resp.status != 200:
                        return []
                    data = await resp.json()
                    return data if isinstance(data, list) else []
            except Exception:
                if attempt < 2:
                    await asyncio.sleep(2)
        return []

    def _apply(self, proxy: Proxy, record: dict | None) -> None:
        if record and record.get("status") == "success":
            proxy.country = record.get("country") or proxy.country
            cc = record.get("countryCode") or ""
            if cc:
                proxy.country_code = str(cc).upper()
            proxy.city = record.get("city") or proxy.city
            proxy.isp = record.get("isp") or proxy.isp
            proxy.org = record.get("org") or proxy.org
            asn, asname = _parse_as(record.get("as"))
            proxy.asn = asn or proxy.asn
            proxy.asname = asname or proxy.asname
            proxy.hosting = record.get("hosting")
            proxy.mobile = bool(record.get("mobile", False))
            proxy.proxy_flag = bool(record.get("proxy", False))
            proxy.kind = classify_kind(
                proxy.hosting,
                proxy.mobile,
                proxy.org,
                proxy.isp,
                proxy.asname,
                proxy.asn,
            )
        else:
            # Source metadata fallback.
            if not proxy.country_code and proxy.meta_country_code:
                proxy.country_code = proxy.meta_country_code
            if not proxy.country and proxy.meta_country:
                proxy.country = proxy.meta_country
            if not proxy.city and proxy.meta_city:
                proxy.city = proxy.meta_city
            if not proxy.org and proxy.meta_org:
                proxy.org = proxy.meta_org
            if not proxy.isp and proxy.meta_isp:
                proxy.isp = proxy.meta_isp
            if not proxy.asn and proxy.meta_asn:
                proxy.asn = proxy.meta_asn
            proxy.kind = classify_kind(
                proxy.hosting,
                proxy.mobile,
                proxy.org,
                proxy.isp,
                proxy.asname,
                proxy.asn,
            )
        proxy.finalize()

    async def enrich(self, proxies: list[Proxy]) -> None:
        if not proxies:
            return

        self.load_cache()
        now = time.time()

        by_ip: dict[str, list[Proxy]] = {}
        for proxy in proxies:
            by_ip.setdefault(proxy.ip, []).append(proxy)

        results: dict[str, dict] = {}
        for ip in by_ip:
            record = self.cache.get(ip)
            if record and self._is_fresh(record):
                results[ip] = record
                self.stats["cache_hits"] += 1

        if self.cfg.geo_enabled:
            missing = [ip for ip in by_ip if ip not in results]
            # Prioritize IPs that appear more often (e.g. multi-protocol entries).
            missing.sort(key=lambda ip: -len(by_ip[ip]))
            if len(missing) > self.cfg.geo_max_per_run:
                self.stats["skipped"] = len(missing) - self.cfg.geo_max_per_run
                missing = missing[: self.cfg.geo_max_per_run]

            if missing:
                connector = aiohttp.TCPConnector(limit=4, ssl=False)
                async with aiohttp.ClientSession(connector=connector) as session:
                    batch_size = max(1, min(100, self.cfg.geo_batch_size))
                    batches = [missing[i:i + batch_size] for i in range(0, len(missing), batch_size)]
                    for index, batch in enumerate(batches, 1):
                        records = await self._batch(session, batch)
                        for ip, record in zip(batch, records):
                            if isinstance(record, dict) and record.get("status") == "success":
                                record["ts"] = now
                                self.cache[ip] = record
                                results[ip] = record
                                self.stats["looked_up"] += 1
                            else:
                                self.cache[ip] = {"status": "fail", "ts": now}
                                self.stats["failed"] += 1
                        if index % 10 == 0 or index == len(batches):
                            print(
                                f"[geo] {index}/{len(batches)} batches | "
                                f"looked_up={self.stats['looked_up']:,} "
                                f"failed={self.stats['failed']:,}",
                                flush=True,
                            )
                        if index < len(batches):
                            # ip-api free tier: 15 batch requests per minute.
                            await asyncio.sleep(4.2)

        for proxy in proxies:
            self._apply(proxy, results.get(proxy.ip))

        self.save_cache()
        print(
            f"[geo] cache_hits={self.stats['cache_hits']:,} "
            f"looked_up={self.stats['looked_up']:,} "
            f"failed={self.stats['failed']:,} skipped={self.stats['skipped']:,}",
            flush=True,
        )
