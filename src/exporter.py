"""Static API / GitHub Pages exporter."""

from __future__ import annotations

import json
import os
import random
import re
import shutil
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import Config
from .models import ANONYMITY_LEVELS, KINDS, PROTOCOLS, Proxy
from .pool import pool_stats
from .scraper import SourceResult


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _write_json(path: Path, obj, pretty: bool = False) -> None:
    if pretty:
        text = json.dumps(obj, ensure_ascii=False, indent=1)
    else:
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    _write_text(path, text + "\n")


def _sort_proxies(proxies: list[Proxy]) -> list[Proxy]:
    return sorted(
        proxies,
        key=lambda p: (
            p.speed_ms if p.speed_ms > 0 else float("inf"),
            p.country_code,
            p.protocol,
            p.address,
        ),
    )


def _txt_lines(proxies: list[Proxy], with_protocol: bool = False) -> str:
    seen: set[str] = set()
    lines: list[str] = []
    for proxy in proxies:
        value = f"{proxy.protocol}://{proxy.address}" if with_protocol else proxy.address
        if value in seen:
            continue
        seen.add(value)
        lines.append(value)
    return "\n".join(lines) + ("\n" if lines else "")


def _is_proto(proxy: Proxy, proto: str) -> bool:
    if proto == "https":
        return proxy.protocol == "https" or proxy.https_capable
    return proxy.protocol == proto


def _count_by(items: list[Proxy], attr: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        value = getattr(item, attr) or "unknown"
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def _country_records(proxies: list[Proxy]) -> list[dict]:
    grouped: dict[str, list[Proxy]] = defaultdict(list)
    for proxy in proxies:
        grouped[proxy.country_code or "ZZ"].append(proxy)

    records = []
    for code, group in grouped.items():
        name = next((p.country for p in group if p.country), code)
        protocols = {proto: sum(1 for p in group if _is_proto(p, proto)) for proto in PROTOCOLS}
        kinds = {kind: sum(1 for p in group if p.kind == kind) for kind in KINDS}
        records.append({
            "code": code,
            "name": name,
            "total": len(group),
            "protocols": protocols,
            "residential": kinds["residential"],
            "datacenter": kinds["datacenter"],
            "mobile": kinds["mobile"],
            "unknown": kinds["unknown"],
        })
    records.sort(key=lambda r: (-r["total"], r["code"]))
    return records


def _source_stats(results: list[SourceResult]) -> list[dict]:
    stats = []
    for result in results:
        stats.append({
            "name": result.source.name,
            "url": result.source.url,
            "origin": result.source.origin,
            "status": result.status,
            "bytes": result.bytes_read,
            "parsed": result.parsed,
            "ok": result.ok,
            "error": result.error[:200],
        })
    stats.sort(key=lambda s: (-s["parsed"], s["name"]))
    return stats


def _build_meta(
    proxies: list[Proxy],
    countries: list[dict],
    pools: list[dict],
    source_stats: list[dict],
    cfg: Config,
    generated_at: str,
    runner_ip: str,
    validation_stats: dict,
) -> dict:
    by_protocol = {proto: sum(1 for p in proxies if _is_proto(p, proto)) for proto in PROTOCOLS}
    by_kind = {kind: sum(1 for p in proxies if p.kind == kind) for kind in KINDS}
    by_anonymity = {level: sum(1 for p in proxies if p.anonymity == level) for level in ANONYMITY_LEVELS}
    by_speed = {tier: sum(1 for p in proxies if p.speed_tier == tier) for tier in ("fast", "medium", "slow", "unknown")}

    top_sources = [s for s in source_stats if s["parsed"] > 0][:30]
    return {
        "version": "1.0.0",
        "generated_at": generated_at,
        "site_title": cfg.site_title,
        "repo_url": cfg.repo_url,
        "total": len(proxies),
        "unique_ips": len({p.ip for p in proxies}),
        "countries": len([c for c in countries if c["code"] != "ZZ"]),
        "by_protocol": by_protocol,
        "by_kind": by_kind,
        "by_anonymity": by_anonymity,
        "by_speed": by_speed,
        "pools_count": cfg.pool_count,
        "pools": [
            {
                "id": p["id"],
                "pad": p["pad"],
                "total": p["total"],
                "residential": p["residential"],
                "datacenter": p["datacenter"],
                "mobile": p["mobile"],
                "unknown": p["unknown"],
                "http": p["http"],
                "https": p["https"],
                "socks4": p["socks4"],
                "socks5": p["socks5"],
            }
            for p in pools
        ],
        "top_countries": countries[:12],
        "sources": {
            "total": len(source_stats),
            "ok": sum(1 for s in source_stats if s["ok"]),
            "failed": sum(1 for s in source_stats if not s["ok"]),
            "parsed": sum(s["parsed"] for s in source_stats),
            "top": top_sources,
        },
        "validation": validation_stats,
        "runner_ip": runner_ip,
    }


def _update_readme(readme_path: Path, meta: dict) -> None:
    if not readme_path.exists():
        return
    block = (
        "<!-- STATS:START -->\n"
        "## Live stats\n\n"
        "| Metric | Value |\n"
        "|---|---|\n"
        f"| Last update | `{meta['generated_at']}` |\n"
        f"| Live proxies | **{meta['total']:,}** |\n"
        f"| Unique IPs | {meta['unique_ips']:,} |\n"
        f"| Countries | {meta['countries']:,} |\n"
        f"| Residential | {meta['by_kind']['residential']:,} |\n"
        f"| Datacenter | {meta['by_kind']['datacenter']:,} |\n"
        f"| Mobile | {meta['by_kind']['mobile']:,} |\n"
        f"| HTTP / HTTPS | {meta['by_protocol']['http']:,} / {meta['by_protocol']['https']:,} |\n"
        f"| SOCKS4 / SOCKS5 | {meta['by_protocol']['socks4']:,} / {meta['by_protocol']['socks5']:,} |\n"
        f"| Routed pools | {meta['pools_count']} |\n"
        "<!-- STATS:END -->"
    )
    content = readme_path.read_text(encoding="utf-8")
    pattern = r"<!-- STATS:START -->.*?<!-- STATS:END -->"
    if re.search(pattern, content, re.DOTALL):
        content = re.sub(pattern, block, content, flags=re.DOTALL)
    else:
        content += "\n\n" + block + "\n"
    readme_path.write_text(content, encoding="utf-8")


def export(
    proxies: list[Proxy],
    source_results: list[SourceResult],
    cfg: Config,
    validation_stats: dict,
    runner_ip: str,
    generated_at: str | None = None,
) -> dict:
    generated_at = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    api = cfg.docs_path / "api" / "v1"
    # Rebuild from scratch so removed countries/pools don't leave stale files.
    shutil.rmtree(api, ignore_errors=True)
    api.mkdir(parents=True, exist_ok=True)

    proxies = _sort_proxies(proxies)
    countries = _country_records(proxies)
    pools = pool_stats(proxies, cfg.pool_count)
    source_stats = _source_stats(source_results)
    meta = _build_meta(proxies, countries, pools, source_stats, cfg, generated_at, runner_ip, validation_stats)

    # Global files ---------------------------------------------------------
    _write_json(api / "meta.json", meta, pretty=True)
    _write_json(api / "all.json", {
        "generated_at": generated_at,
        "count": len(proxies),
        "pools": cfg.pool_count,
        "proxies": [p.to_dict() for p in proxies],
    })
    _write_text(api / "all.txt", _txt_lines(proxies, with_protocol=True))
    _write_text(api / "all_ipport.txt", _txt_lines(proxies, with_protocol=False))

    for proto in PROTOCOLS:
        subset = [p for p in proxies if _is_proto(p, proto)]
        _write_text(api / f"{proto}.txt", _txt_lines(subset, with_protocol=False))

    for kind in KINDS:
        subset = [p for p in proxies if p.kind == kind]
        _write_json(api / "type" / f"{kind}.json", [p.to_dict() for p in subset])
        _write_text(api / "type" / f"{kind}.txt", _txt_lines(subset, with_protocol=False))
        for proto in PROTOCOLS:
            proto_subset = [p for p in subset if _is_proto(p, proto)]
            if proto_subset:
                _write_text(api / "type" / kind / f"{proto}.txt", _txt_lines(proto_subset))
        # Root aliases
        _write_text(api / f"{kind}.txt", _txt_lines(subset, with_protocol=False))

    for level in ANONYMITY_LEVELS:
        subset = [p for p in proxies if p.anonymity == level]
        _write_text(api / "anonymity" / f"{level}.txt", _txt_lines(subset, with_protocol=False))

    for tier in ("fast", "medium", "slow"):
        subset = [p for p in proxies if p.speed_tier == tier]
        _write_text(api / f"{tier}.txt", _txt_lines(subset, with_protocol=False))

    _write_json(api / "countries.json", countries, pretty=True)

    # Country files --------------------------------------------------------
    grouped_countries: dict[str, list[Proxy]] = defaultdict(list)
    for proxy in proxies:
        grouped_countries[proxy.country_code or "ZZ"].append(proxy)

    for code, group in grouped_countries.items():
        country_dir = api / "country"
        _write_json(country_dir / f"{code}.json", [p.to_dict() for p in group])
        _write_text(country_dir / f"{code}.txt", _txt_lines(group, with_protocol=True))
        for proto in PROTOCOLS:
            subset = [p for p in group if _is_proto(p, proto)]
            _write_text(country_dir / code / f"{proto}.txt", _txt_lines(subset))
        for kind in ("residential", "datacenter", "mobile"):
            subset = [p for p in group if p.kind == kind]
            _write_text(country_dir / code / f"{kind}.txt", _txt_lines(subset))

    # Pools ----------------------------------------------------------------
    _write_json(api / "pools.json", {
        "generated_at": generated_at,
        "count": cfg.pool_count,
        "pools": pools,
    }, pretty=True)

    grouped_pools: dict[int, list[Proxy]] = defaultdict(list)
    for proxy in proxies:
        grouped_pools[proxy.pool].append(proxy)

    for pool in pools:
        pad = pool["pad"]
        group = grouped_pools.get(pool["id"], [])
        pool_dir = api / "pools"
        _write_json(pool_dir / f"{pad}.json", [p.to_dict() for p in group])
        _write_text(pool_dir / pad / "all.txt", _txt_lines(group, with_protocol=True))
        for proto in PROTOCOLS:
            subset = [p for p in group if _is_proto(p, proto)]
            _write_text(pool_dir / pad / f"{proto}.txt", _txt_lines(subset))
        for kind in ("residential", "datacenter", "mobile"):
            subset = [p for p in group if p.kind == kind]
            _write_text(pool_dir / pad / f"{kind}.txt", _txt_lines(subset))

    # Extras ---------------------------------------------------------------
    top = proxies[:100]
    _write_json(api / "top.json", [p.to_dict() for p in top])
    random_sample = random.Random(int(datetime.now(timezone.utc).timestamp())).sample(
        proxies, min(200, len(proxies))
    ) if proxies else []
    _write_json(api / "random.json", [p.to_dict() for p in random_sample])
    _write_json(api / "sources.json", source_stats, pretty=True)
    _write_json(api / "schema.json", {
        "proxy": {
            "ip": "string",
            "port": "integer",
            "protocol": "http | https | socks4 | socks5",
            "address": "ip:port",
            "country": "string",
            "country_code": "ISO 3166-1 alpha-2 or ZZ",
            "city": "string",
            "isp": "string",
            "org": "string",
            "asn": "AS number",
            "asname": "string",
            "kind": "residential | datacenter | mobile | unknown",
            "hosting": "boolean | null",
            "mobile": "boolean",
            "proxy_flag": "boolean (ip-api proxy/VPN flag)",
            "anonymity": "elite | anonymous | transparent | unknown",
            "speed_ms": "number",
            "speed_tier": "fast | medium | slow | unknown",
            "last_checked": "ISO-8601 UTC",
            "https_capable": "boolean (HTTP CONNECT over TLS succeeded)",
            "pool": "integer",
            "sources": "array of source names",
        },
        "routing": "pool = fnv1a(client_key) % pools_count; proxy.pool = fnv1a(proxy.address) % pools_count",
    }, pretty=True)

    # State for the repo / Actions -----------------------------------------
    state = {
        "generated_at": generated_at,
        "total": meta["total"],
        "unique_ips": meta["unique_ips"],
        "countries": meta["countries"],
        "by_protocol": meta["by_protocol"],
        "by_kind": meta["by_kind"],
        "by_speed": meta["by_speed"],
        "pools": cfg.pool_count,
        "sources": {
            "total": meta["sources"]["total"],
            "ok": meta["sources"]["ok"],
            "failed": meta["sources"]["failed"],
            "parsed": meta["sources"]["parsed"],
        },
        "validation": validation_stats,
        "runner_ip": runner_ip,
    }
    _write_json(cfg.data_path / "state.json", state, pretty=True)

    # README stats block ---------------------------------------------------
    _update_readme(cfg.root / "README.md", meta)

    print(
        f"[export] {len(proxies):,} proxies | {meta['countries']} countries | "
        f"{cfg.pool_count} pools | {len(countries)} country files",
        flush=True,
    )
    return meta
