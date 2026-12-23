"""Static API / GitHub Pages exporter.

Emits a fine-grained matrix so any combination can be fetched directly, e.g.
HTTP + US + residential = ``api/v1/country/US/http/residential.txt``.
A machine-readable ``catalog.json`` mirrors every facet count so the front-end
can build combinations and show live numbers without downloading the pool.
"""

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

SPEED_TIERS = ["fast", "medium", "slow"]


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
        value = proxy.url if with_protocol else proxy.endpoint
        if value in seen:
            continue
        seen.add(value)
        lines.append(value)
    return "\n".join(lines) + ("\n" if lines else "")


def feed_proxies(proxies: list[Proxy], feed_limit: int) -> list[Proxy]:
    """Client feed (proxy-pool semantics): real-target verified, HTTPS-capable,
    plain HTTP/HTTPS/SOCKS5 only, capped at feed_limit (max 100), fastest first."""
    limit = max(1, min(int(feed_limit or 100), 100))
    allowed = ("http", "https", "socks5")
    out = [
        p for p in proxies
        if p.real_ok is True
        and p.protocol in allowed
        # HTTPS must be proven (CONNECT+TLS / HTTPS echo / HTTPS real target).
        and p.usable
    ]
    out.sort(key=lambda p: (p.speed_ms if p.speed_ms > 0 else float("inf"), p.address))
    return out[:limit]


def _is_proto(proxy: Proxy, proto: str) -> bool:
    if proto == "https":
        return proxy.https_capable
    return proxy.protocol == proto


def _has_proto(proxy: Proxy, proto: str) -> bool:
    return _is_proto(proxy, proto)


def _count_by(items: list[Proxy], attr: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        value = getattr(item, attr) or "unknown"
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def _matrix(proxies: list[Proxy]) -> dict[str, dict[str, int]]:
    """protocol -> kind -> count, using https-capability for the https row."""
    out: dict[str, dict[str, int]] = {}
    for proto in PROTOCOLS:
        row: dict[str, int] = {}
        for kind in KINDS:
            count = sum(1 for p in proxies if _is_proto(p, proto) and p.kind == kind)
            if count:
                row[kind] = count
        if row:
            out[proto] = row
    return out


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
            "matrix": _matrix(group),
        })
    records.sort(key=lambda r: (-r["total"], r["code"]))
    return records


def _source_stats(results: list[SourceResult], proxies: list[Proxy] | None = None) -> list[dict]:
    contributions: dict[str, int] = defaultdict(int)
    for proxy in proxies or []:
        for source in set(proxy.sources):
            contributions[source] += 1
    stats = []
    for result in results:
        alive = contributions[result.source.name]
        stats.append({
            "name": result.source.name,
            "url": result.source.url,
            "origin": result.source.origin,
            "priority": getattr(result.source, "priority", 0),
            "status": result.status,
            "bytes": result.bytes_read,
            "parsed": result.parsed,
            "alive": alive,
            "yield_rate": round(alive / result.parsed, 4) if result.parsed else 0.0,
            "truncated": result.truncated,
            "ok": result.ok,
            "error": result.error[:200],
        })
    stats.sort(key=lambda s: (-s["parsed"], s["name"]))
    return stats


def _origin_breakdown(source_stats: list[dict]) -> list[dict]:
    grouped: dict[str, dict] = {}
    for item in source_stats:
        bucket = grouped.setdefault(item.get("origin") or "public", {"total": 0, "ok": 0, "parsed": 0})
        bucket["total"] += 1
        if item.get("ok"):
            bucket["ok"] += 1
        bucket["parsed"] += int(item.get("parsed") or 0)
    return [
        {"origin": origin, **counts}
        for origin, counts in sorted(grouped.items(), key=lambda kv: -kv[1]["total"])
    ]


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
    real_verified = sum(1 for p in proxies if p.real_ok is True)
    web_verified_count = sum(1 for p in proxies if p.usable)
    feed_count = len(feed_proxies(proxies, cfg.feed_limit))
    return {
        "version": "2.1.0",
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
        "web_verified": web_verified_count,
        "real_verified": real_verified,
        "openai_ok": real_verified,
        "openai_group": real_verified,
        "feed_count": feed_count,
        "real_target": {
            "urls": list(cfg.real_target_urls),
            "ok_statuses": list(cfg.real_target_ok_statuses),
        },
        "pools_count": cfg.pool_count,
        "matrix": _matrix(proxies),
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
                "countries": p["countries"],
            }
            for p in pools
        ],
        "top_countries": countries[:12],
        "sources": {
            "total": len(source_stats),
            "ok": sum(1 for s in source_stats if s["ok"]),
            "failed": sum(1 for s in source_stats if not s["ok"]),
            "parsed": sum(s["parsed"] for s in source_stats),
            "usable": sum(1 for s in source_stats if s["parsed"] > 0),
            "productive": sum(1 for s in source_stats if s["alive"] > 0),
            "origins": _origin_breakdown(source_stats),
            "top": top_sources,
        },
        "validation": validation_stats,
        "runner_ip": runner_ip,
    }


def _build_catalog(proxies: list[Proxy], countries: list[dict], cfg: Config, generated_at: str) -> dict:
    """A compact index the UI uses to build any combination and show counts."""
    return {
        "version": "2.1.0",
        "generated_at": generated_at,
        "total": len(proxies),
        "unique_ips": len({p.ip for p in proxies}),
        "web_verified": sum(1 for p in proxies if p.usable),
        "real_verified": sum(1 for p in proxies if p.real_ok is True),
        "openai_group": sum(1 for p in proxies if p.real_ok is True),
        "feed_count": len(feed_proxies(proxies, cfg.feed_limit)),
        "protocols": [
            {"key": proto, "count": sum(1 for p in proxies if _is_proto(p, proto))}
            for proto in PROTOCOLS
        ],
        "kinds": [
            {"key": kind, "count": sum(1 for p in proxies if p.kind == kind)}
            for kind in KINDS
        ],
        "anonymity": [
            {"key": level, "count": sum(1 for p in proxies if p.anonymity == level)}
            for level in ANONYMITY_LEVELS
        ],
        "speeds": [
            {"key": tier, "count": sum(1 for p in proxies if p.speed_tier == tier)}
            for tier in ("fast", "medium", "slow", "unknown")
        ],
        "countries": countries,
        "pools_count": cfg.pool_count,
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
        f"| Web usable (HTTPS) | {meta.get('web_verified', 0):,} |\n"
        f"| OpenAI verified group | {meta.get('real_verified', 0):,} |\n"
        f"| Client feed | {meta.get('feed_count', 0):,} |\n"
        f"| Sources (ok / total) | {meta['sources']['ok']:,} / {meta['sources']['total']:,} |\n"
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
    source_stats = _source_stats(source_results, proxies)
    meta = _build_meta(proxies, countries, pools, source_stats, cfg, generated_at, runner_ip, validation_stats)
    catalog = _build_catalog(proxies, countries, cfg, generated_at)

    # Global files ---------------------------------------------------------
    _write_json(api / "meta.json", meta, pretty=True)
    _write_json(api / "catalog.json", catalog, pretty=True)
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

    https_verified = [p for p in proxies if _is_proto(p, "https")]
    _write_json(api / "https.json", {
        "generated_at": generated_at,
        "count": len(https_verified),
        "verification": "HTTP CONNECT tunnel, target TLS certificate validation and valid HTTPS IP echo",
        "proxies": [p.to_dict() for p in https_verified],
    })
    _write_text(api / "https_uri.txt", _txt_lines(https_verified, with_protocol=True))

    # Normal-web HTTPS usable group (includes OpenAI-verified proxies) -----
    web_verified = [p for p in proxies if p.usable]
    _write_text(api / "web.txt", _txt_lines(web_verified, with_protocol=False))
    _write_text(api / "web_uri.txt", _txt_lines(web_verified, with_protocol=True))
    _write_json(api / "web.json", {
        "generated_at": generated_at,
        "count": len(web_verified),
        "verification": (
            "HTTPS verified through the proxy: HTTP CONNECT+TLS echo (HTTPS judges) "
            "or HTTPS echo/real target over SOCKS."
        ),
        "proxies": [p.to_dict() for p in web_verified],
    })

    # OpenAI-verified group (subset of normal-web usable) ------------------
    real_verified = [p for p in proxies if p.real_ok is True]
    _write_text(api / "openai.txt", _txt_lines(real_verified, with_protocol=False))
    _write_text(api / "openai_uri.txt", _txt_lines(real_verified, with_protocol=True))
    _write_json(api / "openai.json", {
        "generated_at": generated_at,
        "count": len(real_verified),
        "verification": (
            "Proxy completed a request to the real upstream (default "
            "https://api.openai.com/v1/models) with HTTP 200 or 401; 403 means blocked."
        ),
        "targets": list(cfg.real_target_urls),
        "ok_statuses": list(cfg.real_target_ok_statuses),
        "proxies": [p.to_dict() for p in real_verified],
    })
    feed = feed_proxies(proxies, cfg.feed_limit)
    _write_text(api / "feed.txt", _txt_lines(feed, with_protocol=True))
    _write_json(api / "feed.json", {
        "generated_at": generated_at,
        "count": len(feed),
        "limit": max(1, min(int(cfg.feed_limit or 100), 100)),
        "rules": "OpenAI group: real_ok == true, protocol in (http, https, socks5), (https_capable or web_tls or real_tls), fastest first",
        "proxies": [p.to_dict() for p in feed],
    })

    # Type × protocol ------------------------------------------------------
    for kind in KINDS:
        subset = [p for p in proxies if p.kind == kind]
        _write_json(api / "type" / f"{kind}.json", [p.to_dict() for p in subset])
        _write_text(api / "type" / f"{kind}.txt", _txt_lines(subset, with_protocol=False))
        for proto in PROTOCOLS:
            proto_subset = [p for p in subset if _is_proto(p, proto)]
            _write_json(api / "type" / kind / f"{proto}.json", [p.to_dict() for p in proto_subset])
            _write_text(api / "type" / kind / f"{proto}.txt", _txt_lines(proto_subset))
        # Root aliases
        _write_text(api / f"{kind}.txt", _txt_lines(subset, with_protocol=False))

    # Anonymity × protocol -------------------------------------------------
    for level in ANONYMITY_LEVELS:
        subset = [p for p in proxies if p.anonymity == level]
        _write_text(api / "anonymity" / f"{level}.txt", _txt_lines(subset, with_protocol=False))
        for proto in PROTOCOLS:
            proto_subset = [p for p in subset if _is_proto(p, proto)]
            if proto_subset:
                _write_text(api / "anonymity" / level / f"{proto}.txt", _txt_lines(proto_subset))

    for tier in SPEED_TIERS:
        subset = [p for p in proxies if p.speed_tier == tier]
        _write_text(api / f"{tier}.txt", _txt_lines(subset, with_protocol=False))

    _write_json(api / "countries.json", countries, pretty=True)

    # Country matrix -------------------------------------------------------
    grouped_countries: dict[str, list[Proxy]] = defaultdict(list)
    for proxy in proxies:
        grouped_countries[proxy.country_code or "ZZ"].append(proxy)

    for code, group in grouped_countries.items():
        country_dir = api / "country" / code
        _write_json(api / "country" / f"{code}.json", [p.to_dict() for p in group])
        _write_text(api / "country" / f"{code}.txt", _txt_lines(group, with_protocol=True))
        for proto in PROTOCOLS:
            proto_group = [p for p in group if _is_proto(p, proto)]
            _write_text(country_dir / f"{proto}.txt", _txt_lines(proto_group))
            # country × protocol × kind — the "HTTP US residential" case.
            # Always written so every URL is deterministic, even when empty.
            for kind in KINDS:
                combo = [p for p in proto_group if p.kind == kind]
                _write_text(country_dir / proto / f"{kind}.txt", _txt_lines(combo))
        for kind in KINDS:
            kind_group = [p for p in group if p.kind == kind]
            _write_text(country_dir / f"{kind}.txt", _txt_lines(kind_group))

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
        pool_dir = api / "pools" / pad
        _write_json(api / "pools" / f"{pad}.json", [p.to_dict() for p in group])
        _write_text(pool_dir / "all.txt", _txt_lines(group, with_protocol=True))
        for proto in PROTOCOLS:
            proto_group = [p for p in group if _is_proto(p, proto)]
            _write_text(pool_dir / f"{proto}.txt", _txt_lines(proto_group))
            for kind in KINDS:
                combo = [p for p in proto_group if p.kind == kind]
                _write_text(pool_dir / proto / f"{kind}.txt", _txt_lines(combo))
        for kind in KINDS:
            kind_group = [p for p in group if p.kind == kind]
            _write_text(pool_dir / f"{kind}.txt", _txt_lines(kind_group))

    # Extras ---------------------------------------------------------------
    top = proxies[:100]
    _write_json(api / "top.json", [p.to_dict() for p in top])
    random_sample = random.Random(int(datetime.now(timezone.utc).timestamp())).sample(
        proxies, min(200, len(proxies))
    ) if proxies else []
    _write_json(api / "random.json", [p.to_dict() for p in random_sample])
    _write_json(api / "sources.json", source_stats, pretty=True)
    _write_json(api / "schema.json", {
        "version": "2.1.0",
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
            "https_capable": "boolean (HTTPS IP echo through HTTP CONNECT succeeded with target TLS certificate validation)",
            "username": "string (optional proxy auth)",
            "password": "string (optional proxy auth)",
            "verdict": "ok | not_a_proxy | auth_required | target_limited | timeout | tls_error | transparent | precheck_failed | dead",
            "ok_count": "integer (consecutive verified successes)",
            "fail_streak": "integer (consecutive failed runs)",
            "real_ok": "boolean | null (real upstream probe, 200/401)",
            "real_status": "HTTP status string from the real target (000 = unreachable)",
            "real_checked": "ISO-8601 UTC of the last real-target probe",
            "real_tls": "boolean (real-target probe succeeded over https://)",
            "web_tls": "boolean (HTTPS echo judge succeeded through the proxy)",
            "usable": "boolean (HTTPS works for normal websites: https_capable OR web_tls OR real_tls)",
            "openai_ok": "boolean (real_ok, OpenAI-verified group)",
            "pool": "integer",
            "sources": "array of source names",
        },
        "paths": {
            "all": "api/v1/all.txt",
            "protocol": "api/v1/{proto}.txt",
            "https_verified_json": "api/v1/https.json",
            "https_verified_uri": "api/v1/https_uri.txt",
            "web_usable": "api/v1/web.txt",
            "web_usable_json": "api/v1/web.json",
            "web_usable_uri": "api/v1/web_uri.txt",
            "openai_group": "api/v1/openai.txt",
            "openai_verified": "api/v1/openai.txt",
            "openai_verified_json": "api/v1/openai.json",
            "openai_verified_uri": "api/v1/openai_uri.txt",
            "client_feed": "api/v1/feed.txt",
            "client_feed_json": "api/v1/feed.json",
            "type": "api/v1/type/{kind}.txt",
            "type_protocol": "api/v1/type/{kind}/{proto}.txt",
            "anonymity": "api/v1/anonymity/{level}.txt",
            "country": "api/v1/country/{CC}.txt",
            "country_protocol": "api/v1/country/{CC}/{proto}.txt",
            "country_type": "api/v1/country/{CC}/{kind}.txt",
            "country_protocol_type": "api/v1/country/{CC}/{proto}/{kind}.txt",
            "pool": "api/v1/pools/{NN}/all.txt",
            "pool_protocol": "api/v1/pools/{NN}/{proto}.txt",
            "pool_protocol_type": "api/v1/pools/{NN}/{proto}/{kind}.txt",
            "catalog": "api/v1/catalog.json",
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
        "web_verified": meta.get("web_verified", 0),
        "real_verified": meta.get("real_verified", 0),
        "openai_ok": meta.get("openai_ok", 0),
        "openai_group": meta.get("openai_group", 0),
        "feed_count": meta.get("feed_count", 0),
        "pools": cfg.pool_count,
        "sources": {
            "total": meta["sources"]["total"],
            "ok": meta["sources"]["ok"],
            "failed": meta["sources"]["failed"],
            "parsed": meta["sources"]["parsed"],
            "usable": meta["sources"]["usable"],
            "productive": meta["sources"]["productive"],
        },
        "validation": validation_stats,
        "runner_ip": runner_ip,
    }
    _write_json(cfg.data_path / "state.json", state, pretty=True)

    # README stats block ---------------------------------------------------
    _update_readme(cfg.root / "README.md", meta)

    combo_files = (
        len(grouped_countries) * (1 + len(PROTOCOLS) + len(PROTOCOLS) * len(KINDS) + len(KINDS))
        + cfg.pool_count * (1 + len(PROTOCOLS) + len(PROTOCOLS) * len(KINDS) + len(KINDS))
    )
    print(
        f"[export] {len(proxies):,} proxies | {meta['countries']} countries | "
        f"{cfg.pool_count} pools | ~{combo_files} matrix files",
        flush=True,
    )
    return meta
