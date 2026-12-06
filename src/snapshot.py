"""Re-export a verified snapshot without pretending it was checked again."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import aiohttp

from .config import Config
from .exporter import export
from .models import Proxy
from .network import read_bounded
from .pool import assign_pools
from .scraper import SourceResult
from .site import build_site
from .sources import Source


def restore_verified_snapshot(cache: dict, meta: dict) -> list[Proxy]:
    validation = meta.get("validation", {})
    if not cache.get("generated_at") or cache["generated_at"] != meta.get("generated_at"):
        raise ValueError("Cached and published snapshots differ; run normal validation instead")
    if validation.get("skipped"):
        raise ValueError("Cannot republish a snapshot with skipped validation")
    rows = cache.get("proxies", [])
    expected = validation.get("retained_for_next_run")
    if not rows or len(rows) != expected or expected != validation.get("alive") or cache.get("count") != len(rows):
        raise ValueError("Incomplete verified snapshot")
    proxies = [Proxy.from_dict(row) for row in rows]
    if len({p.key for p in proxies}) != len(proxies):
        raise ValueError("Duplicate nodes in verified snapshot")
    for proxy in proxies:
        if not proxy.is_alive or proxy.speed_ms <= 0 or not proxy.last_checked:
            raise ValueError("Node is missing verification evidence")
        datetime.strptime(proxy.last_checked, "%Y-%m-%dT%H:%M:%SZ")
    return proxies


async def republish_cached(cfg: Config) -> None:
    cache = json.loads((cfg.data_path / "last_alive.json").read_text(encoding="utf-8"))
    base = cfg.pages_url.rstrip("/") + "/api/v1/"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
        async def fetch(name: str):
            async with session.get(base + name, headers={"Cache-Control": "no-cache"}) as response:
                response.raise_for_status()
                raw, truncated = await read_bounded(response.content, 8_000_000)
                if truncated:
                    raise ValueError("Published snapshot response is truncated")
                return json.loads(raw)
        meta = await fetch("meta.json")
        sources = await fetch("sources.json")
        latest = await fetch("meta.json")
        if meta["generated_at"] != latest["generated_at"]:
            raise ValueError("Published snapshot changed during download; retry")

    proxies = restore_verified_snapshot(cache, meta)
    results = [SourceResult(
        source=Source(name=s["name"], url=s["url"], origin=s.get("origin", "public")),
        status=s["status"], bytes_read=s["bytes"], parsed=s["parsed"],
        error=s.get("error", ""), ok=s["ok"], truncated=s.get("truncated", False),
    ) for s in sources]
    validation = dict(meta["validation"])
    validation["exported"] = len(proxies)
    validation["republished_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assign_pools(proxies, cfg.pool_count)
    export(proxies, results, cfg, validation, meta.get("runner_ip", ""), cache["generated_at"])
    build_site(cfg, cache["generated_at"])
    print(f'[republish] {len(proxies):,} verified nodes; original check times preserved; snapshot={cache["generated_at"]}', flush=True)
