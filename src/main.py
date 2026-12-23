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
from .realtarget import probe_direct_candidates
from .scraper import Scraper
from .site import build_site
from .sources import build_sources, parse_static_proxies
from .validator import Validator

STREAKS_FILE = "streaks.json"


def load_streaks(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def update_streaks(path: Path, checked: list[Proxy], alive: list[Proxy], max_fail: int) -> dict:
    """Persist consecutive-failure counts across runs (proxy-pool eviction).

    Verified proxies reset to zero; checked-but-dead proxies increment; entries
    that reach ``max_fail`` consecutive failures are evicted from tracking.
    """
    data = load_streaks(path)
    alive_keys = {f"{p.protocol}://{p.address}" for p in alive}
    for proxy in alive:
        data[f"{proxy.protocol}://{proxy.address}"] = {"fail": 0, "ok": proxy.ok_count}
    for proxy in checked:
        key = f"{proxy.protocol}://{proxy.address}"
        if key in alive_keys or not proxy.last_checked:
            continue
        entry = data.get(key)
        if not isinstance(entry, dict):
            entry = {"fail": 0, "ok": 0}
        entry["fail"] = int(entry.get("fail", 0) or 0) + 1
        data[key] = entry
    evicted = [k for k, v in data.items() if isinstance(v, dict) and int(v.get("fail", 0) or 0) >= max(1, max_fail)]
    for key in evicted:
        data.pop(key, None)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)
    return {"tracked": len(data), "evicted": len(evicted), "evicted_sample": evicted[:20]}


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
        families = {s.split()[0].lower() for s in p.sources if s not in ("previous-run", "static")}
        return (-len(families), hashlib.sha256(p.url.encode()).digest())

    def pinned(p: Proxy) -> bool:
        # Keep verified history, user static entries and the small paid/
        # authenticated Webshare set even when the candidate cap is tiny.
        return "previous-run" in p.sources or "static" in p.sources or "Webshare API" in p.sources

    previous = sorted((p for p in proxies if pinned(p)), key=rank)
    # The limit budgets discovery, never evicts a previously verified node.
    selected = list(previous)
    if len(selected) >= limit:
        return selected
    groups: dict[str, deque] = defaultdict(deque)
    for proxy in sorted((p for p in proxies if not pinned(p)), key=rank):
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


def filter_usable(proxies: list[Proxy], cfg: Config) -> list[Proxy]:
    """Usability gate: keep proxies that proved HTTPS works for normal websites
    (echo judge over HTTPS / CONNECT+TLS) OR passed the OpenAI real-target
    probe (200/401). OpenAI-verified proxies are also exported as their own
    group (openai.txt / openai.json). Static proxies are exempt."""
    if not cfg.require_usability:
        return list(proxies)
    return [p for p in proxies if "static" in p.sources or p.usable or p.openai_ok]


def trim_alive(proxies: list[Proxy], limit: int) -> list[Proxy]:
    """Keep a diverse mix instead of only the fastest datacenter IPs."""
    if limit <= 0 or len(proxies) <= limit:
        return proxies

    def speed_key(p: Proxy) -> float:
        return p.speed_ms if p.speed_ms > 0 else float("inf")

    selected: list[Proxy] = []
    selected_ids: set[int] = set()
    # User-configured static proxies are never trimmed.
    for proxy in sorted((p for p in proxies if "static" in p.sources), key=speed_key):
        if len(selected) < limit:
            selected.append(proxy)
            selected_ids.add(id(proxy))
    budget = max(0, limit - len(selected))
    quotas = {
        "residential": int(budget * 0.45),
        "datacenter": int(budget * 0.35),
        "mobile": int(budget * 0.10),
        "unknown": int(budget * 0.10),
    }
    for kind, quota in quotas.items():
        group = sorted((p for p in proxies if p.kind == kind and id(p) not in selected_ids), key=speed_key)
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
    parser.add_argument("--skip-real-target", action="store_true", help="Disable the real-target (OpenAI) probe")
    parser.add_argument("--skip-direct", action="store_true", help="Disable direct real-target ingest")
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
    if args.skip_real_target:
        cfg.real_target_probe = False
        cfg.require_usability = False
    if args.skip_direct:
        cfg.direct_ingest = False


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

    static_proxies = parse_static_proxies(cfg)
    if static_proxies:
        scraped.extend(static_proxies)
        print(f"[static] injected {len(static_proxies):,} fixed proxies", flush=True)

    proxies = dedupe(scraped)
    print(f"[dedupe] {len(proxies):,} unique proxy/protocol records", flush=True)

    previous: list[Proxy] = []
    if cfg.include_previous:
        previous = load_previous(cfg.data_path / "last_alive.json")
        if previous:
            proxies = dedupe(proxies + previous)
            print(f"[previous] merged {len(previous):,} cached alive proxies -> {len(proxies):,}", flush=True)

    unique_candidates = len(proxies)
    pool_candidates = list(proxies)
    previous_keys = {p.key for p in previous}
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

    # Direct ingest (proxy-pool): probe fresh candidates from high-yield
    # sources straight against the real target and admit the survivors even
    # when the echo judge produced a false negative (common for SOCKS).
    direct_stats: dict = {}
    if cfg.direct_ingest and not args.skip_validate and not args.skip_real_target:
        direct_names = set(cfg.direct_sources)
        direct_pool = [
            p for p in pool_candidates
            if (set(p.sources) & direct_names) and p.key not in previous_keys and not p.is_alive
        ]
        if direct_pool:
            direct_ok, direct_stats = await probe_direct_candidates(direct_pool, cfg)
            alive_by_key = {p.key: p for p in alive}
            merged_new = 0
            for proxy in direct_ok:
                existing = alive_by_key.get(proxy.key)
                if existing is not None:
                    existing.real_ok = proxy.real_ok
                    existing.real_status = proxy.real_status
                    existing.real_checked = proxy.real_checked
                    if existing.speed_ms <= 0 and proxy.speed_ms > 0:
                        existing.speed_ms = proxy.speed_ms
                    if proxy.https_capable:
                        existing.https_capable = True
                    if "direct-real-target" not in existing.sources:
                        existing.sources.append("direct-real-target")
                else:
                    alive.append(proxy)
                    alive_by_key[proxy.key] = proxy
                    merged_new += 1
            direct_stats["merged_new"] = merged_new
            print(
                f"[direct] tested={direct_stats.get('tested', 0):,} "
                f"admitted={direct_stats.get('added', 0):,} merged_new={merged_new:,}",
                flush=True,
            )
    validation_stats["direct_ingest"] = direct_stats
    validation_stats["alive_with_direct"] = len(alive)

    # Usability gate: only export proxies that actually passed the real target
    # over HTTPS (or SOCKS real_tls). This is the "scraped means usable" step.
    if cfg.require_usability and cfg.real_target_probe and not args.skip_validate:
        before_gate = len(alive)
        alive = filter_usable(alive, cfg)
        validation_stats["usability_gate"] = {
            "before": before_gate,
            "kept": len(alive),
            "dropped": before_gate - len(alive),
        }
        print(
            f"[usability] kept={len(alive):,}/{before_gate:,} "
            f"(HTTPS normal-web usable OR OpenAI 200/401 verified)",
            flush=True,
        )

    # Consecutive-failure bookkeeping (eviction after max_fail failed runs).
    eviction = update_streaks(
        cfg.data_path / STREAKS_FILE,
        [p for p in proxies if p.last_checked],
        alive,
        cfg.max_fail,
    )
    validation_stats["eviction"] = eviction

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
    # Secrets and host-specific wiring come from the environment so they are
    # never committed to config.yaml.
    if not cfg.webshare_key:
        cfg.webshare_key = os.environ.get("WEBSHARE_KEY", "").strip()
    if not cfg.upstream_proxy:
        cfg.upstream_proxy = os.environ.get("PSPM_UPSTREAM_PROXY", "").strip()
    apply_overrides(cfg, args)
    try:
        raise SystemExit(asyncio.run(run(cfg, args)))
    except KeyboardInterrupt:
        raise SystemExit(130)


if __name__ == "__main__":
    main()
