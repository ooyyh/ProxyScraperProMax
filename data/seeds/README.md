# FOFA seed catalog

Generated from the FOFA intelligence pack:

- `fofa_endpoints.json` — 78 verified / candidate data endpoints
- `fofa_pool_hosts.json` — 424 self-hosted proxy pool / manager hosts
- `fofa_providers.json` — 1200 provider pages (rotated per run)
- `fofa_api_catalog.json` — 372 proxy API / TXT candidates
- `fofa_subscriptions.json` — 61 subscription endpoints
- `fofa_sample_proxies.json` — 286 concrete ip:port samples

Regenerate with:

```bash
python tools/build_fofa_seeds.py --fofa-dir "<path-to-fofa-pack>"
```
