"""Configuration loading and defaults."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


DEFAULT_JUDGE_URLS = [
    "http://checkip.amazonaws.com",
    "http://httpbin.org/ip",
    "http://api.ipify.org?format=json",
    "http://icanhazip.com",
]


@dataclass
class Config:
    # Network
    fetch_timeout: int = 15
    validate_timeout: int = 10
    precheck_timeout: int = 4

    # Concurrency
    fetch_concurrency: int = 100
    precheck_concurrency: int = 400
    validate_concurrency: int = 240
    socks_concurrency: int = 96

    # Limits
    max_candidates: int = 60000
    max_alive: int = 0  # Unlimited public export; retain every verified node.
    max_per_source: int = 20000
    fetch_max_bytes: int = 8_000_000
    validate_retry_limit: int = 1500
    precheck_retry_limit: int = 1500
    judge_attempts: int = 2

    # Validation
    precheck: bool = True
    judge_urls: list[str] = field(default_factory=lambda: list(DEFAULT_JUDGE_URLS))
    anonymity: bool = True
    check_https: bool = True
    https_judge_urls: list[str] = field(default_factory=lambda: [
        "https://api.ipify.org?format=json", "https://icanhazip.com", "https://checkip.amazonaws.com",
    ])

    # Geo
    geo_enabled: bool = True
    geo_cache_ttl_days: int = 7
    geo_batch_size: int = 100
    geo_max_per_run: int = 6000

    # Pools
    pool_count: int = 16

    # Source groups
    sources_public: bool = True
    sources_fofa_endpoints: bool = True
    sources_fofa_api_catalog: bool = True
    sources_fofa_pool_hosts: bool = True
    sources_fofa_providers: bool = True
    sources_fofa_subscriptions: bool = False
    sources_fofa_samples: bool = True

    # FOFA sampling
    fofa_endpoint_limit: int = 250
    fofa_api_catalog_limit: int = 300
    fofa_pool_host_limit: int = 400
    fofa_provider_sample: int = 150
    fofa_subscription_limit: int = 60
    fofa_sample_limit: int = 2000

    # Output
    docs_dir: str = "docs"
    data_dir: str = "data"
    seeds_dir: str = "data/seeds"
    site_title: str = "ProxyScraper ProMax"
    repo_url: str = "https://github.com/ooyyh/ProxyScraperProMax"
    pages_url: str = ""

    include_previous: bool = True

    # Runtime
    root: Path = field(default_factory=lambda: Path(__file__).resolve().parent.parent)

    @property
    def docs_path(self) -> Path:
        return self.root / self.docs_dir

    @property
    def data_path(self) -> Path:
        return self.root / self.data_dir

    @property
    def seeds_path(self) -> Path:
        return self.root / self.seeds_dir

    @classmethod
    def from_dict(cls, data: dict[str, Any], root: Path | None = None) -> "Config":
        cfg = cls()
        if root is not None:
            cfg.root = root

        simple_keys = [
            "fetch_timeout", "validate_timeout", "precheck_timeout",
            "fetch_concurrency", "precheck_concurrency", "validate_concurrency", "socks_concurrency",
            "max_candidates", "max_alive", "max_per_source",
            "fetch_max_bytes", "validate_retry_limit", "precheck_retry_limit", "judge_attempts",
            "precheck", "anonymity", "check_https", "include_previous",
        ]
        for key in simple_keys:
            if key in data:
                setattr(cfg, key, data[key])

        if isinstance(data.get("judge_urls"), list) and data["judge_urls"]:
            cfg.judge_urls = [str(u) for u in data["judge_urls"]]
        if isinstance(data.get("https_judge_urls"), list) and data["https_judge_urls"]:
            cfg.https_judge_urls = [str(u) for u in data["https_judge_urls"]]

        geo = data.get("geo") or {}
        if isinstance(geo, dict):
            cfg.geo_enabled = bool(geo.get("enabled", cfg.geo_enabled))
            cfg.geo_cache_ttl_days = int(geo.get("cache_ttl_days", cfg.geo_cache_ttl_days))
            cfg.geo_batch_size = int(geo.get("batch_size", cfg.geo_batch_size))
            cfg.geo_max_per_run = int(geo.get("max_per_run", cfg.geo_max_per_run))

        pools = data.get("pools") or {}
        if isinstance(pools, dict):
            cfg.pool_count = max(1, int(pools.get("count", cfg.pool_count)))

        sources = data.get("sources") or {}
        if isinstance(sources, dict):
            cfg.sources_public = bool(sources.get("public", cfg.sources_public))
            cfg.sources_fofa_endpoints = bool(sources.get("fofa_endpoints", cfg.sources_fofa_endpoints))
            cfg.sources_fofa_api_catalog = bool(sources.get("fofa_api_catalog", cfg.sources_fofa_api_catalog))
            cfg.sources_fofa_pool_hosts = bool(sources.get("fofa_pool_hosts", cfg.sources_fofa_pool_hosts))
            cfg.sources_fofa_providers = bool(sources.get("fofa_providers", cfg.sources_fofa_providers))
            cfg.sources_fofa_subscriptions = bool(
                sources.get("fofa_subscriptions", cfg.sources_fofa_subscriptions)
            )
            cfg.sources_fofa_samples = bool(sources.get("fofa_samples", cfg.sources_fofa_samples))

        fofa = data.get("fofa") or {}
        if isinstance(fofa, dict):
            cfg.fofa_endpoint_limit = int(fofa.get("endpoint_limit", cfg.fofa_endpoint_limit))
            cfg.fofa_api_catalog_limit = int(fofa.get("api_catalog_limit", cfg.fofa_api_catalog_limit))
            cfg.fofa_pool_host_limit = int(fofa.get("pool_host_limit", cfg.fofa_pool_host_limit))
            cfg.fofa_provider_sample = int(fofa.get("provider_sample", cfg.fofa_provider_sample))
            cfg.fofa_subscription_limit = int(fofa.get("subscription_limit", cfg.fofa_subscription_limit))
            cfg.fofa_sample_limit = int(fofa.get("sample_limit", cfg.fofa_sample_limit))

        output = data.get("output") or {}
        if isinstance(output, dict):
            cfg.docs_dir = str(output.get("docs_dir", cfg.docs_dir))
            cfg.data_dir = str(output.get("data_dir", cfg.data_dir))
            cfg.seeds_dir = str(output.get("seeds_dir", cfg.seeds_dir))
            cfg.site_title = str(output.get("site_title", cfg.site_title))
            cfg.repo_url = str(output.get("repo_url", cfg.repo_url))
            cfg.pages_url = str(output.get("pages_url", cfg.pages_url))

        return cfg


def load_config(path: str | Path, root: Path | None = None) -> Config:
    path = Path(path)
    if not path.exists():
        return Config(root=root)
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Config root must be a mapping: {path}")
    return Config.from_dict(data, root=root)
