"""CLI entry point: scrape -> validate -> geo/classify -> pools -> static site."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict, deque

from . import __version__
from .config import Config, load_config
from .exporter import export
from .geo import GeoEnricher
from .models import Proxy
from .pool import assign_pools
from .scraper import Scraper
from .site import build_site
from .sources import build_sources
from .validator import Validator


def dedupe(proxies: list[Proxy]) -> list[Proxy]:
    seen: dict[tuple[str, int, str], Proxy] = {}
    for proxy in proxies:
        # Public "HTTPS" lists describe HTTP CONNECT proxies, not TLS-to-proxy
        # endpoints. Merge them with HTTP and probe CONNECT afresh every run.
        if proxy.protocol == "https":
            proxy.protocol = "http"
        key = proxy.key
        if key in seen:
            existing = seen[key]
            existing.merge_meta(proxy)
            for source in proxy.sources or [proxy.source]:
                existing.add_source(source)
        else:
            if not proxy.sources and proxy.source:
                proxy.sources = [proxy.source]
            seen[key] = proxy
    return list(seen.values())


def load_previous(path: Path) -> list[Proxy]:
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
        items = data.get("proxies", []) if isinstance(data, dict) else []
        out: list[Proxy] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            proxy = Proxy.from_dict(item)
            proxy.is_alive = False
            proxy.source = "previous-run"
            proxy.add_source("previous-run")
            out.append(proxy)
        return out
    except Exception:
        return []


def load_fofa_samples(cfg: Config) -> list[Proxy]:
    path = cfg.seeds_path / "fofa_sample_proxies.json"
    if not cfg.sources_fofa_samples or not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            items = json.load(fh)
    except Exception:
        return []
    if not isinstance(items, list):
        return []

    from .scraper import is_public_ip

    out: list[Proxy] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        address = str(item.get("address") or "").strip()
        if ":" not in address:
            continue
        ip, _, port_text = address.rpartition(":")
        try:
            port = int(port_text)
        except ValueError:
            continue
        proto = str(item.get("protocol") or "http").lower()
        if proto not in ("http", "https", "socks4", "socks5"):
            proto = "http"
        if not is_public_ip(ip) or not (1 <= port <= 65535):
            continue
        proxy = Proxy(ip=ip, port=port, protocol=proto, source="FOFA sample")
        proxy.sources = ["FOFA sample"]
        out.append(proxy)
        if len(out) >= cfg.fofa_sample_limit:
            break
    return out


def save_last_alive(path: Path, proxies: list[Proxy], generated_at: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": generated_at,
        "count": len(proxies),
        "proxies": [p.to_dict() for p in proxies],
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def cap_candidates(proxies: list[Proxy], limit: int) -> list[Proxy]:
    if limit <= 0 or len(proxies) <= limit:
        return proxies
    def rank(p: Proxy):
        # Mirrors/formats from one publisher are not independent endorsements.
        families = {s.split()[0].lower() for s in p.sources if s != "previous-run"}
        return (-len(families), hashlib.sha256(p.url.encode()).digest())

    previous = sorted((p for p in proxies if "previous-run" in p.sources), key=rank)
    # The limit budgets discovery, never evicts a previously verified node.
    selected = list(previous)
    if len(selected) >= limit:
        return selected
    groups: dict[str, deque] = defaultdict(deque)
    for proxy in sorted((p for p in proxies if "previous-run" not in p.sources), key=rank):
        groups[proxy.protocol].append(proxy)
    # Reserve exploration capacity for each protocol instead of letting a
    # giant mirrored list consume the complete budget. Redistribute spare slots.
    order = ("http", "http", "http", "https", "socks4", "socks5")
    order += tuple(sorted(set(groups) - set(order)))
    while len(selected) < limit and any(groups.values()):
        for protocol in order:
            if groups[protocol] and len(selected) < limit:
                selected.append(groups[protocol].popleft())
    return selected


def trim_alive(proxies: list[Proxy], limit: int) -> list[Proxy]:
    """Keep a diverse mix instead of only the fastest datacenter IPs."""
    if limit <= 0 or len(proxies) <= limit:
        return proxies

    def speed_key(p: Proxy) -> float:
        return p.speed_ms if p.speed_ms > 0 else float("inf")

    quotas = {
        "residential": int(limit * 0.45),
        "datacenter": int(limit * 0.35),
        "mobile": int(limit * 0.10),
        "unknown": int(limit * 0.10),
    }
    selected: list[Proxy] = []
    selected_ids: set[int] = set()
    for kind, quota in quotas.items():
        group = sorted((p for p in proxies if p.kind == kind), key=speed_key)
        for proxy in group[:quota]:
            selected.append(proxy)
            selected_ids.add(id(proxy))

    if len(selected) < limit:
        remaining = sorted((p for p in proxies if id(p) not in selected_ids), key=speed_key)
        selected.extend(remaining[: limit - len(selected)])

    selected = selected[:limit]
    selected.sort(key=speed_key)
    return selected


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ProxyScraper ProMax")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--limit-sources", type=int, default=None, help="Debug: cap number of sources")
    parser.add_argument("--max-candidates", type=int, default=None)
    parser.add_argument("--max-alive", type=int, default=None, help="Public export limit (0 = unlimited)")
    parser.add_argument("--republish-cached", action="store_true", help="Republish all nodes from the last verified snapshot, preserving check times")
    parser.add_argument("--max-geo", type=int, default=None)
    parser.add_argument("--provider-sample", type=int, default=None)
    parser.add_argument("--skip-validate", action="store_true", help="Debug: skip liveness checks")
    parser.add_argument("--skip-geo", action="store_true", help="Skip geo enrichment")
    parser.add_argument("--no-precheck", action="store_true", help="Disable TCP pre-check")
    parser.add_argument("--no-previous", action="store_true", help="Do not merge previous run's alive list")
    return parser.parse_args()


def apply_overrides(cfg: Config, args: argparse.Namespace) -> None:
    if args.max_candidates is not None:
        cfg.max_candidates = args.max_candidates
    if args.max_alive is not None:
        cfg.max_alive = args.max_alive
    if args.max_geo is not None:
        cfg.geo_max_per_run = args.max_geo
    if args.provider_sample is not None:
        cfg.fofa_provider_sample = args.provider_sample
    if args.skip_geo:
        cfg.geo_enabled = False
    if args.no_precheck:
        cfg.precheck = False
    if args.no_previous:
        cfg.include_previous = False


async def run(cfg: Config, args: argparse.Namespace) -> int:
    if args.republish_cached:
        from .snapshot import republish_cached
        await republish_cached(cfg)
        return 0
    started = time.monotonic()
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    print("=" * 72)
    print(f"ProxyScraper ProMax v{__version__}")
    print(f"repo={cfg.repo_url} | pools={cfg.pool_count} | generated_at={generated_at}")
    print("=" * 72, flush=True)

    sources = build_sources(cfg, limit=args.limit_sources)
    print(f"[sources] {len(sources):,} endpoints queued", flush=True)
    if not sources:
        print("[sources] nothing to do", flush=True)
        return 1

    scraper = Scraper(cfg, sources)
    scraped, source_results = await scraper.run()
    print(f"[scrape] {len(scraped):,} raw proxy records", flush=True)

    fofa_samples = load_fofa_samples(cfg)
    if fofa_samples:
        scraped.extend(fofa_samples)
        print(f"[fofa] injected {len(fofa_samples):,} sample proxies", flush=True)

    proxies = dedupe(scraped)
    print(f"[dedupe] {len(proxies):,} unique proxy/protocol records", flush=True)

    if cfg.include_previous:
        previous = load_previous(cfg.data_path / "last_alive.json")
        if previous:
            proxies = dedupe(proxies + previous)
            print(f"[previous] merged {len(previous):,} cached alive proxies -> {len(proxies):,}", flush=True)

    unique_candidates = len(proxies)
    proxies = cap_candidates(proxies, cfg.max_candidates)
    print(f"[candidates] {len(proxies):,} proxies queued for validation", flush=True)

    if args.skip_validate:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for proxy in proxies:
            proxy.is_alive = True
            proxy.last_checked = now
        alive = proxies
        validation_stats = {"candidates": len(proxies), "checked": len(proxies), "alive": len(alive), "dead": 0, "skipped": True}
        runner_ip = ""
        print("[validate] skipped (debug mode)", flush=True)
    else:
        validator = Validator(cfg)
        alive = await validator.validate(proxies)
        validation_stats = dict(validator.stats)
        runner_ip = validator.runner_ip

    validation_stats["unique_discovered"] = unique_candidates
    validation_stats["not_checked_budget"] = max(0, unique_candidates - len(proxies))
    validation_stats["previous_candidates"] = sum("previous-run" in p.sources for p in proxies)
    validation_stats["previous_alive"] = sum("previous-run" in p.sources for p in alive)
    validation_stats["new_alive"] = len(alive) - validation_stats["previous_alive"]

    geo = GeoEnricher(cfg, cfg.data_path / "geo_cache.json")
    await geo.enrich(alive)

    # Carry every verified node into the next run. An optional public export
    # limit must not erase healthy history from the rolling cache.
    retained_alive = list(alive)
    validation_stats["retained_for_next_run"] = len(retained_alive)
    alive = trim_alive(alive, cfg.max_alive)
    validation_stats["exported"] = len(alive)
    assign_pools(alive, cfg.pool_count)

    export(
        proxies=alive,
        source_results=source_results,
        cfg=cfg,
        validation_stats=validation_stats,
        runner_ip=runner_ip,
        generated_at=generated_at,
    )
    build_site(cfg, generated_at)
    save_last_alive(cfg.data_path / "last_alive.json", retained_alive, generated_at)

    elapsed = time.monotonic() - started
    by_proto: dict[str, int] = {}
    by_kind: dict[str, int] = {}
    for proxy in alive:
        by_proto[proxy.protocol] = by_proto.get(proxy.protocol, 0) + 1
        by_kind[proxy.kind] = by_kind.get(proxy.kind, 0) + 1

    print("=" * 72)
    print(f"[done] alive={len(alive):,} | sources={len(source_results):,} | {elapsed:.0f}s")
    print(f"[done] protocols={by_proto} | kinds={by_kind}")
    print(f"[done] site={cfg.docs_path} | api={cfg.docs_path / 'api' / 'v1'}")
    print("=" * 72, flush=True)
    return 0


def main() -> None:
    args = parse_args()
    root = Path(args.config).resolve().parent if Path(args.config).exists() else Path.cwd()
    cfg = load_config(args.config, root=root)
    apply_overrides(cfg, args)
    try:
        raise SystemExit(asyncio.run(run(cfg, args)))
    except KeyboardInterrupt:
        raise SystemExit(130)


if __name__ == "__main__":
    main()
