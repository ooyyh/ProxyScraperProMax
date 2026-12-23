"""Tests for the yuripu1997/proxy-pool port: sources, strict checks, real-target probe."""
import argparse
import asyncio
import json
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import aiohttp
from aiohttp import web

from src.config import Config, DEFAULT_DIRECT_SOURCES, load_config
from src.exporter import export, feed_proxies
from src.main import cap_candidates, dedupe, filter_usable, trim_alive, update_streaks
from src.models import Proxy
from src.realtarget import CURL_BIN, _apply_probe, _curl_command, probe_direct_candidates, probe_real_targets
from src.scraper import parse_json, parse_text
from src.sources import (
    PROXY_POOL_SOURCE_URLS,
    Source,
    build_public_sources,
    build_sources,
    build_webshare_source,
    parse_static_proxies,
)
from src.validator import Validator, add_nonce, looks_like_html, looks_rate_limited, new_nonce


# ---------------------------------------------------------------------------
# Local test servers
# ---------------------------------------------------------------------------

class FakeHttpProxy:
    """Canned HTTP proxy. Replies to absolute-form GETs without connecting out."""

    REASONS = {200: "OK", 401: "Unauthorized", 403: "Forbidden", 407: "Proxy Authentication Required",
               429: "Too Many Requests", 500: "Internal Server Error"}

    def __init__(self, respond=None):
        self.respond = respond or self.default_respond
        self.requests: list[str] = []
        self.server = None
        self.port = 0

    @staticmethod
    def default_respond(url: str):
        path = urlsplit(url).path
        if path.endswith("/v1/models"):
            return 401, "application/json", b'{"error":"missing key"}'
        if path.endswith("/blocked"):
            return 403, "text/html", b"<html><title>Just a moment</title></html>"
        if path.endswith("/html"):
            return 200, "text/html; charset=utf-8", b"<!DOCTYPE html><html><head><title>Home</title></head><body>hi</body></html>"
        if path.endswith("/limitedtext"):
            return 200, "text/plain", b"Rate limited, try again later"
        if path.endswith("/limited"):
            return 429, "text/plain", b"slow down"
        if path.endswith("/auth"):
            return 407, "text/plain", b"Proxy Authentication Required"
        if path.endswith("/json"):
            return 200, "application/json", b'{"origin":"8.8.8.8","headers":{}}'
        return 200, "text/plain", b"8.8.8.8"

    async def _handle(self, reader, writer):
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5)
            line = head.split(b"\r\n", 1)[0].decode("latin-1")
            parts = line.split()
            url = parts[1] if len(parts) > 1 else ""
            self.requests.append(url)
            status, ctype, body = self.respond(url)
            reason = self.REASONS.get(status, "OK")
            response = (
                f"HTTP/1.1 {status} {reason}\r\nContent-Type: {ctype}\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            ).encode() + body
            writer.write(response)
            await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def start(self):
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def stop(self):
        self.server.close()
        await self.server.wait_closed()


class FakeSocks5Proxy:
    """Canned SOCKS5 server (no auth) that answers every tunnel with a fixed HTTP response."""

    def __init__(self, body: bytes = b"8.8.8.8", status: str = "200 OK", content_type: str = "text/plain"):
        self.body = body
        self.status = status
        self.content_type = content_type
        self.server = None
        self.port = 0

    async def _handle(self, reader, writer):
        try:
            version, count = await reader.readexactly(2)
            await reader.readexactly(count)
            writer.write(b"\x05\x00")
            await writer.drain()
            request = await reader.readexactly(4)
            atyp = request[3]
            if atyp == 1:
                await reader.readexactly(4)
            elif atyp == 3:
                length = (await reader.readexactly(1))[0]
                await reader.readexactly(length)
            elif atyp == 4:
                await reader.readexactly(16)
            await reader.readexactly(2)
            writer.write(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x50")
            await writer.drain()
            await reader.readuntil(b"\r\n\r\n")
            response = (
                f"HTTP/1.1 {self.status}\r\nContent-Type: {self.content_type}\r\n"
                f"Content-Length: {len(self.body)}\r\nConnection: close\r\n\r\n"
            ).encode() + self.body
            writer.write(response)
            await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def start(self):
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def stop(self):
        self.server.close()
        await self.server.wait_closed()


async def start_web(handler):
    app = web.Application()
    app.router.add_route("GET", "/{path:.*}", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1]


def closed_port() -> int:
    import socket
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


# ---------------------------------------------------------------------------
# Sources / config / model tests
# ---------------------------------------------------------------------------

class SourcePortTests(unittest.TestCase):
    def test_every_proxy_pool_source_url_is_registered(self):
        urls = {s.url for s in build_public_sources()}
        missing = [u for u in PROXY_POOL_SOURCE_URLS if u not in urls]
        self.assertEqual(missing, [])

    def test_public_sources_sorted_by_priority_and_direct_names_resolve(self):
        cfg = Config(sources_fofa_endpoints=False, sources_fofa_api_catalog=False,
                     sources_fofa_pool_hosts=False, sources_fofa_providers=False,
                     sources_fofa_subscriptions=False, sources_fofa_samples=False)
        sources = build_sources(cfg)
        names = {s.name for s in sources}
        for name in DEFAULT_DIRECT_SOURCES:
            self.assertIn(name, names)
        priorities = [s.priority for s in sources if s.origin == "public"]
        self.assertEqual(priorities, sorted(priorities, reverse=True))
        self.assertEqual(sources[0].name, "ProxyScrape v4 SOCKS5")

    def test_webshare_source_requires_key_and_has_auth_header(self):
        without = build_webshare_source(Config())
        self.assertEqual(without, [])
        with_key = build_webshare_source(Config(webshare_key="secret-key"))
        self.assertEqual(len(with_key), 1)
        self.assertEqual(with_key[0].headers["Authorization"], "Token secret-key")
        self.assertEqual(with_key[0].parser, "json")

    def test_webshare_json_parsing_keeps_auth_and_skips_invalid(self):
        source = Source("Webshare API", "https://example.test", "http", "json", "webshare")
        payload = json.dumps({"results": [
            {"proxy_address": "1.1.1.1", "port": 8080, "username": "u1", "password": "p1", "valid": True},
            {"proxy_address": "8.8.8.8", "port": 8080, "username": "u2", "password": "p2", "valid": False},
        ]})
        rows = parse_json(payload, source, 50)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].username, "u1")
        self.assertEqual(rows[0].password, "p1")
        self.assertEqual(rows[0].url, "http://u1:p1@1.1.1.1:8080")
        self.assertEqual(rows[0].proxy_url, "http://u1:p1@1.1.1.1:8080")

    def test_static_proxy_parser_supports_auth_schemes_and_private_hosts(self):
        cfg = Config(static_proxies=[
            "http://user:pass@10.0.0.1:8080",
            "socks5://127.0.0.1:1080",
            "1.2.3.4:3128",
            "bad-entry",
        ])
        rows = parse_static_proxies(cfg)
        self.assertEqual([(p.protocol, p.ip, p.port) for p in rows], [
            ("http", "10.0.0.1", 8080), ("socks5", "127.0.0.1", 1080), ("http", "1.2.3.4", 3128),
        ])
        self.assertEqual(rows[0].username, "user")
        self.assertEqual(rows[0].password, "pass")
        self.assertEqual(rows[0].sources, ["static"])

    def test_static_proxies_survive_candidate_cap_and_trim(self):
        static = Proxy("127.0.0.1", 7890, "http", sources=["static"])
        fresh = [Proxy(f"1.0.0.{i}", 80, "http", sources=["pub"]) for i in range(1, 30)]
        self.assertIn(static, cap_candidates(fresh + [static], 2))
        alive = [Proxy(f"1.0.0.{i}", 80, "http", kind="datacenter", sources=["pub"], speed_ms=1) for i in range(1, 30)]
        trimmed = trim_alive(alive + [static], 3)
        self.assertIn(static, trimmed)

    def test_proxy_roundtrip_preserves_new_fields(self):
        p = Proxy("1.1.1.1", 8080, "http", sources=["s"], username="u", password="p",
                  verdict="ok", ok_count=4, fail_streak=2, real_ok=True, real_status="401",
                  real_checked="2026-12-23T00:00:00Z", real_tls=True, web_tls=True, https_capable=True)
        again = Proxy.from_dict(p.to_dict())
        self.assertEqual(again.to_dict(), p.to_dict())
        self.assertTrue(again.real_tls)
        self.assertTrue(again.web_tls)
        self.assertTrue(again.usable)
        self.assertTrue(again.openai_ok)
        self.assertEqual(again.endpoint, "u:p@1.1.1.1:8080")
        self.assertEqual(again.proxy_url, "http://u:p@1.1.1.1:8080")

    def test_usable_predicate_and_filter_gate(self):
        # OpenAI-verified HTTP proxy (HTTPS proven via CONNECT).
        openai_http = Proxy("1.1.1.1", 80, "http", real_ok=True, https_capable=True)
        # HTTP proxy usable for normal HTTPS websites, blocked by OpenAI (403).
        web_only_http = Proxy("1.1.1.2", 80, "http", real_ok=False, https_capable=True)
        # Echo-only HTTP proxy (no HTTPS proof, no OpenAI) -> dropped.
        echo_only = Proxy("1.1.1.3", 80, "http", real_ok=None, https_capable=False)
        # SOCKS5 verified via HTTPS echo judge only (normal web usable).
        web_socks = Proxy("1.1.1.4", 1080, "socks5", real_ok=False, web_tls=True)
        # SOCKS5 OpenAI-verified over HTTPS real target.
        openai_socks = Proxy("1.1.1.5", 1080, "socks5", real_ok=True, real_tls=True)
        # SOCKS5 OpenAI-verified via http:// real target only -> kept by OpenAI group.
        socks_http_target = Proxy("1.1.1.6", 1080, "socks5", real_ok=True)
        # SOCKS5 echo-only -> dropped.
        socks_echo_only = Proxy("1.1.1.7", 1080, "socks5")
        static = Proxy("127.0.0.1", 7890, "http", sources=["static"], real_ok=False)
        rows = [openai_http, web_only_http, echo_only, web_socks, openai_socks,
                socks_http_target, socks_echo_only, static]
        self.assertTrue(openai_http.usable)
        self.assertTrue(web_only_http.usable)
        self.assertFalse(echo_only.usable)
        self.assertTrue(web_socks.usable)
        self.assertTrue(openai_socks.usable)
        self.assertFalse(socks_http_target.usable)
        self.assertTrue(socks_http_target.openai_ok)
        self.assertTrue(openai_http.openai_ok)
        self.assertFalse(web_only_http.openai_ok)
        self.assertEqual(filter_usable(rows, Config(require_usability=False)), rows)
        gated = filter_usable(rows, Config(require_usability=True))
        self.assertEqual(gated, [openai_http, web_only_http, web_socks, openai_socks,
                                 socks_http_target, static])

    def test_config_yaml_enables_proxy_pool_features(self):
        cfg = load_config(Path(__file__).resolve().parents[1] / "config.yaml")
        self.assertTrue(cfg.real_target_probe)
        self.assertTrue(cfg.direct_ingest)
        self.assertTrue(cfg.use_nonce)
        self.assertTrue(cfg.drop_transparent)
        self.assertEqual(cfg.max_fail, 3)
        self.assertEqual(cfg.real_target_ok_statuses, [200, 401])
        self.assertEqual(cfg.real_target_engine, "curl")
        self.assertTrue(cfg.require_usability)
        self.assertEqual(cfg.feed_limit, 100)
        for name in cfg.direct_sources:
            self.assertIn(name, DEFAULT_DIRECT_SOURCES)
        # Dataclass defaults stay hermetic for unit tests.
        self.assertFalse(Config().real_target_probe)
        self.assertFalse(Config().direct_ingest)

    def test_config_parses_string_lists(self):
        cfg = Config.from_dict({
            "static_proxies": "http://1.1.1.1:80, socks5://2.2.2.2:1080",
            "direct_sources": "ProxyScrape v4 SOCKS5, monosans SOCKS5",
            "real_target_ok_statuses": ["200", "401"],
        })
        self.assertEqual(cfg.static_proxies, ["http://1.1.1.1:80", "socks5://2.2.2.2:1080"])
        self.assertEqual(cfg.direct_sources, ["ProxyScrape v4 SOCKS5", "monosans SOCKS5"])
        self.assertEqual(cfg.real_target_ok_statuses, [200, 401])


# ---------------------------------------------------------------------------
# Strict validation tests
# ---------------------------------------------------------------------------

class StrictValidationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.proxies = []
        self.runners = []
        self.judge_queries = []

    async def asyncTearDown(self):
        for proxy in self.proxies:
            await proxy.stop()
        for runner in self.runners:
            await runner.cleanup()

    async def proxy(self, respond=None):
        p = FakeHttpProxy(respond)
        await p.start()
        self.proxies.append(p)
        return p

    async def check_http(self, validator, row):
        async with aiohttp.ClientSession() as session:
            await validator._check_http(row, session, asyncio.Semaphore(1))

    async def judge(self):
        async def handler(request):
            self.judge_queries.append(request.query_string)
            path = request.path
            if path == "/html":
                return web.Response(text="<html><head><title>Home</title></head><body>hi</body></html>",
                                    content_type="text/html")
            if path == "/auth":
                return web.Response(status=407, text="auth")
            if path == "/limited":
                return web.Response(status=429, text="slow")
            if path == "/limitedtext":
                return web.Response(text="Rate limited, try again later", content_type="text/plain")
            if path == "/json":
                return web.json_response({"origin": "8.8.8.8", "headers": {}})
            return web.Response(text="1.1.1.1")
        runner, port = await start_web(handler)
        self.runners.append(runner)
        return f"http://127.0.0.1:{port}"

    async def test_nonce_helpers(self):
        self.assertEqual(add_nonce("http://a.test/ip", "abc"), "http://a.test/ip?_pc=abc")
        self.assertEqual(add_nonce("http://a.test/ip?x=1", "abc"), "http://a.test/ip?x=1&_pc=abc")
        self.assertEqual(add_nonce("http://a.test/ip?x=1#f", "abc"), "http://a.test/ip?x=1&_pc=abc#f")
        n1, n2 = new_nonce(), new_nonce()
        self.assertEqual(len(n1), 12)
        self.assertNotEqual(n1, n2)

    async def test_probe_sends_fresh_nonce_to_judge(self):
        base = await self.judge()
        validator = Validator(Config(judge_urls=[f"{base}/ip"]))
        async with aiohttp.ClientSession() as session:
            ok1 = await validator._probe(session, f"{base}/ip")
            ok2 = await validator._probe(session, f"{base}/ip")
        self.assertEqual(ok1[0], "1.1.1.1")
        self.assertEqual(ok2[0], "1.1.1.1")
        self.assertEqual(len(self.judge_queries), 2)
        nonces = []
        for query in self.judge_queries:
            parsed = parse_qs(query)
            self.assertIn("_pc", parsed)
            nonces.append(parsed["_pc"][0])
        self.assertEqual(len(set(nonces)), 2)
        self.assertTrue(all(len(n) == 12 for n in nonces))

    async def test_nonce_can_be_disabled(self):
        base = await self.judge()
        validator = Validator(Config(judge_urls=[f"{base}/ip"], use_nonce=False))
        async with aiohttp.ClientSession() as session:
            await validator._probe(session, f"{base}/ip")
        self.assertEqual(self.judge_queries, [""])

    async def test_html_homepage_is_not_a_proxy_and_exits_early(self):
        proxy = await self.proxy()
        validator = Validator(Config(check_https=False, judge_attempts=2,
                                     judge_urls=["http://j1.test/html", "http://j2.test/html"]))
        row = Proxy("127.0.0.1", proxy.port, "http")
        await self.check_http(validator, row)
        self.assertFalse(row.is_alive)
        self.assertEqual(row.verdict, "not_a_proxy")
        self.assertEqual(len(proxy.requests), 1)  # second judge skipped
        self.assertEqual(row.fail_streak, 1)
        self.assertEqual(row.ok_count, 0)

    async def test_407_is_auth_required_and_exits_early(self):
        proxy = await self.proxy()
        validator = Validator(Config(check_https=False, judge_attempts=2,
                                     judge_urls=["http://j1.test/auth", "http://j2.test/auth"]))
        row = Proxy("127.0.0.1", proxy.port, "http")
        await self.check_http(validator, row)
        self.assertFalse(row.is_alive)
        self.assertEqual(row.verdict, "auth_required")
        self.assertEqual(len(proxy.requests), 1)
        self.assertNotIn(row.key, validator.transient)

    async def test_rate_limit_status_is_transient(self):
        proxy = await self.proxy()
        validator = Validator(Config(check_https=False, judge_attempts=1,
                                     judge_urls=["http://j.test/limited"]))
        row = Proxy("127.0.0.1", proxy.port, "http")
        await self.check_http(validator, row)
        self.assertFalse(row.is_alive)
        self.assertEqual(row.verdict, "http_429")
        self.assertIn(row.key, validator.transient)

    async def test_rate_limit_body_is_target_limited_not_html(self):
        self.assertTrue(looks_rate_limited("Rate limited, try again later", "text/plain"))
        self.assertFalse(looks_rate_limited("<html>Rate limited</html>", "text/html"))
        self.assertTrue(looks_like_html("<html><title>x</title></html>", "text/plain"))
        proxy = await self.proxy()
        validator = Validator(Config(check_https=False, judge_attempts=1,
                                     judge_urls=["http://j.test/limitedtext"]))
        row = Proxy("127.0.0.1", proxy.port, "http")
        await self.check_http(validator, row)
        self.assertFalse(row.is_alive)
        self.assertEqual(row.verdict, "target_limited")
        self.assertIn(row.key, validator.transient)

    async def test_transparent_proxy_is_dropped_by_default(self):
        proxy = await self.proxy(lambda url: (
            200, "application/json", b'{"origin":"1.1.1.1","headers":{}}',
        ))
        validator = Validator(Config(check_https=False, judge_attempts=1,
                                     judge_urls=["http://j.test/ip"]))
        validator.runner_ip = "1.1.1.1"
        dropped = Proxy("127.0.0.1", proxy.port, "http")
        await self.check_http(validator, dropped)
        self.assertFalse(dropped.is_alive)
        self.assertEqual(dropped.verdict, "transparent")
        self.assertEqual(dropped.anonymity, "transparent")
        self.assertEqual(dropped.fail_streak, 1)

        kept_validator = Validator(Config(check_https=False, judge_attempts=1, drop_transparent=False,
                                          judge_urls=["http://j.test/ip"]))
        kept_validator.runner_ip = "1.1.1.1"
        kept = Proxy("127.0.0.1", proxy.port, "http")
        await self.check_http(kept_validator, kept)
        self.assertTrue(kept.is_alive)
        self.assertEqual(kept.verdict, "ok")
        self.assertEqual(kept.anonymity, "transparent")
        self.assertEqual(kept.ok_count, 1)
        self.assertEqual(kept.fail_streak, 0)

    async def test_alive_proxy_increments_ok_count_and_resets_fail_streak(self):
        proxy = await self.proxy()
        validator = Validator(Config(check_https=False, judge_attempts=1,
                                     judge_urls=["http://j.test/ip"]))
        row = Proxy("127.0.0.1", proxy.port, "http", ok_count=2, fail_streak=2)
        await self.check_http(validator, row)
        self.assertTrue(row.is_alive)
        self.assertEqual(row.verdict, "ok")
        self.assertEqual(row.ok_count, 3)
        self.assertEqual(row.fail_streak, 0)
        self.assertTrue(row.last_checked)

    async def test_socks_proxy_with_auth_fields_still_forwards(self):
        socks = FakeSocks5Proxy()
        await socks.start()
        self.proxies.append(socks)
        validator = Validator(Config(check_https=False, judge_attempts=1,
                                     judge_urls=["http://j.test/ip"]))
        row = Proxy("127.0.0.1", socks.port, "socks5")
        await validator._check_socks(row, asyncio.Semaphore(1))
        self.assertTrue(row.is_alive)
        self.assertEqual(row.verdict, "ok")
        self.assertFalse(row.web_tls)

    async def test_socks_https_judge_marks_web_tls(self):
        from unittest.mock import AsyncMock
        validator = Validator(Config(check_https=True, judge_attempts=1,
                                     judge_urls=["http://echo.test"],
                                     https_judge_urls=["https://echo.test"]))
        validator._probe = AsyncMock(side_effect=[
            ("", 0, None, "timeout"),
            ("8.8.8.8", 20.0, None, ""),
        ])
        row = Proxy("1.1.1.1", 1080, "socks5")
        await validator._check_socks(row, asyncio.Semaphore(1))
        self.assertTrue(row.is_alive)
        self.assertEqual(row.verdict, "ok")
        self.assertTrue(row.web_tls)
        self.assertFalse(row.https_capable)  # stays HTTP CONNECT only
        self.assertTrue(row.usable)


# ---------------------------------------------------------------------------
# Real-target probe + direct ingest
# ---------------------------------------------------------------------------

class RealTargetTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.proxies = []

    async def asyncTearDown(self):
        for proxy in self.proxies:
            await proxy.stop()

    async def proxy(self, respond=None):
        p = FakeHttpProxy(respond)
        await p.start()
        self.proxies.append(p)
        return p

    async def test_probe_annotates_statuses_and_respects_fresh_window_and_limit(self):
        ok = await self.proxy()
        blocked = await self.proxy(lambda url: (403, "text/html", b"<html>blocked</html>"))
        cfg = Config(real_target_urls=["http://real.test/v1/models"], real_target_timeout=2,
                     real_target_concurrency=4, real_target_fresh_hours=6)
        p_ok = Proxy("127.0.0.1", ok.port, "http", is_alive=True)
        p_blocked = Proxy("127.0.0.1", blocked.port, "http", is_alive=True)
        p_dead = Proxy("127.0.0.1", closed_port(), "http", is_alive=True)
        stats = await probe_real_targets([p_ok, p_blocked, p_dead], cfg)
        self.assertEqual(stats["probed"], 3)
        self.assertEqual(stats["ok"], 1)
        self.assertEqual(stats["failed"], 2)
        self.assertTrue(p_ok.real_ok)
        self.assertEqual(p_ok.real_status, "401")
        self.assertTrue(p_ok.real_checked)
        self.assertFalse(p_blocked.real_ok)
        self.assertEqual(p_blocked.real_status, "403")
        self.assertFalse(p_dead.real_ok)
        self.assertEqual(p_dead.real_status, "000")
        # Fresh results are skipped on the next run.
        again = await probe_real_targets([p_ok], cfg)
        self.assertEqual(again["probed"], 0)
        self.assertEqual(again["skipped_fresh"], 1)
        # Stale timestamps are re-probed.
        p_ok.real_checked = "2020-01-01T00:00:00Z"
        stale = await probe_real_targets([p_ok], cfg)
        self.assertEqual(stale["probed"], 1)
        self.assertEqual(stale["ok"], 1)
        # Limit caps the probe count.
        p_ok.real_checked = ""
        cfg.real_target_limit = 1
        limited = await probe_real_targets([p_ok, p_blocked], cfg)
        self.assertEqual(limited["probed"], 1)

    async def test_probe_accepts_200_and_401_only(self):
        p200 = await self.proxy(lambda url: (200, "application/json", b"{}"))
        cfg = Config(real_target_urls=["http://real.test/v1/models"], real_target_ok_statuses=[200, 401])
        cfg.real_target_timeout = 2
        row = Proxy("127.0.0.1", p200.port, "http", is_alive=True)
        stats = await probe_real_targets([row], cfg, force=True)
        self.assertEqual(stats["ok"], 1)
        self.assertTrue(row.real_ok)

    async def test_real_target_probe_over_socks5(self):
        socks = FakeSocks5Proxy(body=b"", status="401 Unauthorized", content_type="application/json")
        await socks.start()
        self.proxies.append(socks)
        cfg = Config(real_target_urls=["http://real.test/v1/models"], real_target_timeout=3)
        row = Proxy("127.0.0.1", socks.port, "socks5", is_alive=True)
        stats = await probe_real_targets([row], cfg, force=True)
        self.assertEqual(stats["probed"], 1)
        self.assertEqual(stats["ok"], 1)
        self.assertEqual(row.real_status, "401")
        self.assertTrue(row.real_ok)

    async def test_direct_ingest_admits_only_real_target_survivors(self):
        ok = await self.proxy()
        bad = await self.proxy(lambda url: (403, "text/html", b"<html>blocked</html>"))
        cfg = Config(real_target_urls=["http://real.test/v1/models"], real_target_timeout=2,
                     direct_limit=10, direct_concurrency=4)
        p_ok = Proxy("127.0.0.1", ok.port, "http", sources=["ProxyScrape v4 SOCKS5"])
        p_bad = Proxy("127.0.0.1", bad.port, "http", sources=["ProxyScrape v4 SOCKS5"])
        accepted, stats = await probe_direct_candidates([p_ok, p_bad], cfg)
        self.assertEqual(stats["tested"], 2)
        self.assertEqual(stats["added"], 1)
        self.assertEqual([p for p in accepted], [p_ok])
        self.assertTrue(p_ok.is_alive)
        self.assertEqual(p_ok.verdict, "ok")
        self.assertTrue(p_ok.real_ok)
        self.assertIn("direct-real-target", p_ok.sources)
        self.assertTrue(p_ok.last_checked)
        self.assertFalse(p_ok.https_capable)  # http:// target does not prove CONNECT
        self.assertFalse(p_bad.is_alive)
        self.assertFalse(p_bad.real_ok)

    def test_direct_https_target_marks_https_capable_for_http_proxy(self):
        row = Proxy("1.1.1.1", 8080, "http")
        good = _apply_probe(row, "401", 120.0, "https://api.openai.com/v1/models", {200, 401},
                            "2026-12-23T00:00:00Z", mark_alive=True)
        self.assertTrue(good)
        self.assertTrue(row.https_capable)
        self.assertTrue(row.real_tls)
        self.assertTrue(row.usable)
        sock = Proxy("1.1.1.1", 1080, "socks5")
        _apply_probe(sock, "401", 90.0, "https://api.openai.com/v1/models", {200, 401},
                     "2026-12-23T00:00:00Z", mark_alive=True)
        self.assertFalse(sock.https_capable)  # schema: https_capable = HTTP CONNECT only
        self.assertTrue(sock.real_tls)       # but HTTPS is proven end-to-end over SOCKS
        self.assertTrue(sock.web_tls)
        self.assertTrue(sock.usable)
        self.assertTrue(sock.openai_ok)
        # An http:// real target does not prove HTTPS.
        plain = Proxy("1.1.1.2", 8080, "http")
        _apply_probe(plain, "401", 10.0, "http://real.test/v1/models", {200, 401},
                     "2026-12-23T00:00:00Z", mark_alive=True)
        self.assertFalse(plain.real_tls)
        self.assertFalse(plain.usable)

    def test_curl_command_builder(self):
        p = Proxy("1.2.3.4", 8080, "http", username="u", password="p")
        cmd = _curl_command(p, "https://api.openai.com/v1/models", 10, "http://127.0.0.1:7897")
        self.assertIn("-x", cmd)
        self.assertIn("http://u:p@1.2.3.4:8080", cmd)
        self.assertIn("--proxy-basic", cmd)
        self.assertIn("--preproxy", cmd)
        self.assertIn("http://127.0.0.1:7897", cmd)
        self.assertIn("--noproxy", cmd)
        self.assertEqual(cmd[-1], "https://api.openai.com/v1/models")
        self.assertIn("socks5h://1.2.3.4:1080", _curl_command(Proxy("1.2.3.4", 1080, "socks5"), "https://x", 5))
        self.assertIn("socks4a://1.2.3.4:1080", _curl_command(Proxy("1.2.3.4", 1080, "socks4"), "https://x", 5))
        no_auth = _curl_command(Proxy("1.2.3.4", 8080, "http"), "https://x", 5)
        self.assertNotIn("--proxy-basic", no_auth)

    @unittest.skipUnless(CURL_BIN, "curl not installed")
    async def test_real_target_curl_engine_against_local_proxy(self):
        ok = await self.proxy()
        blocked = await self.proxy(lambda url: (403, "text/html", b"<html>blocked</html>"))
        cfg = Config(real_target_urls=["http://real.test/v1/models"], real_target_timeout=3,
                     real_target_engine="curl")
        p_ok = Proxy("127.0.0.1", ok.port, "http", is_alive=True)
        p_bad = Proxy("127.0.0.1", blocked.port, "http", is_alive=True)
        stats = await probe_real_targets([p_ok, p_bad], cfg, force=True)
        self.assertEqual(stats["probed"], 2)
        self.assertEqual(stats["ok"], 1)
        self.assertEqual(p_ok.real_status, "401")
        self.assertTrue(p_ok.real_ok)
        self.assertEqual(p_bad.real_status, "403")
        self.assertFalse(p_bad.real_ok)


# ---------------------------------------------------------------------------
# Export + eviction tests
# ---------------------------------------------------------------------------

class ExportAndEvictionTests(unittest.TestCase):
    def test_openai_and_feed_exports(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = Config(root=Path(directory), pool_count=1, feed_limit=100,
                         real_target_urls=["https://api.openai.com/v1/models"])
            rows = [
                Proxy("1.1.1.1", 8080, "http", real_ok=True, https_capable=True, speed_ms=50, last_checked="2026-12-23T00:00:00Z"),
                Proxy("8.8.8.8", 8080, "http", real_ok=True, https_capable=False, speed_ms=10, last_checked="2026-12-23T00:00:00Z"),
                Proxy("8.8.4.4", 1080, "socks4", real_ok=True, https_capable=True, speed_ms=5, last_checked="2026-12-23T00:00:00Z"),
                Proxy("1.0.0.1", 8080, "http", real_ok=False, https_capable=True, speed_ms=5, last_checked="2026-12-23T00:00:00Z"),
                Proxy("1.0.0.2", 1080, "socks5", real_ok=True, https_capable=True, speed_ms=80, last_checked="2026-12-23T00:00:00Z"),
                Proxy("1.0.0.4", 1080, "socks5", real_ok=True, https_capable=False, real_tls=True, speed_ms=20, last_checked="2026-12-23T00:00:00Z"),
                Proxy("1.0.0.5", 1080, "socks5", real_ok=True, https_capable=False, real_tls=False, speed_ms=15, last_checked="2026-12-23T00:00:00Z"),
                Proxy("1.0.0.3", 8080, "http", real_ok=None, https_capable=True, speed_ms=1, last_checked="2026-12-23T00:00:00Z"),
            ]
            export(rows, [], cfg, {}, "")
            api = cfg.docs_path / "api" / "v1"
            openai = json.loads((api / "openai.json").read_text(encoding="utf-8"))
            self.assertEqual(openai["count"], 6)
            self.assertEqual((api / "openai.txt").read_text().splitlines(),
                             ["8.8.4.4:1080", "8.8.8.8:8080", "1.0.0.5:1080", "1.0.0.4:1080", "1.1.1.1:8080", "1.0.0.2:1080"])
            # Feed: real_ok + (https_capable or real_tls) + http/https/socks5, fastest first.
            feed_lines = (api / "feed.txt").read_text().splitlines()
            self.assertEqual(feed_lines, ["socks5://1.0.0.4:1080", "http://1.1.1.1:8080", "socks5://1.0.0.2:1080"])
            feed_json = json.loads((api / "feed.json").read_text(encoding="utf-8"))
            self.assertEqual(feed_json["count"], 3)
            meta = json.loads((api / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["real_verified"], 6)
            self.assertEqual(meta["openai_ok"], 6)
            self.assertEqual(meta["web_verified"], 6)
            self.assertEqual(meta["feed_count"], 3)
            web = json.loads((api / "web.json").read_text(encoding="utf-8"))
            self.assertEqual(web["count"], 6)
            self.assertEqual(len((api / "web.txt").read_text().splitlines()), 6)
            catalog = json.loads((api / "catalog.json").read_text(encoding="utf-8"))
            self.assertEqual(catalog["real_verified"], 6)
            self.assertEqual(catalog["feed_count"], 3)
            schema = json.loads((api / "schema.json").read_text(encoding="utf-8"))
            self.assertIn("openai_verified", schema["paths"])
            self.assertIn("client_feed", schema["paths"])
            self.assertIn("real_ok", schema["proxy"])
            state = json.loads((cfg.data_path / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["real_verified"], 6)

    def test_feed_cap_is_hard_100_and_filters(self):
        rows = [Proxy(f"1.0.{i // 250}.{i % 250 + 1}", 8000, "http", real_ok=True,
                      https_capable=True, speed_ms=i) for i in range(150)]
        self.assertEqual(len(feed_proxies(rows, 100)), 100)
        self.assertEqual(len(feed_proxies(rows, 500)), 100)
        bad = Proxy("9.9.9.9", 80, "socks4", real_ok=True, https_capable=True, speed_ms=1)
        self.assertNotIn(bad, feed_proxies(rows + [bad], 100))

    def test_export_txt_includes_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = Config(root=Path(directory), pool_count=1)
            row = Proxy("1.1.1.1", 8080, "http", username="u", password="p",
                        last_checked="2026-12-23T00:00:00Z")
            row.finalize()
            export([row], [], cfg, {}, "")
            api = cfg.docs_path / "api" / "v1"
            self.assertEqual((api / "all.txt").read_text().strip(), "http://u:p@1.1.1.1:8080")
            self.assertEqual((api / "all_ipport.txt").read_text().strip(), "u:p@1.1.1.1:8080")

    def test_streaks_increment_and_evict_at_max_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "streaks.json"
            alive = Proxy("1.1.1.1", 80, "http", ok_count=1, last_checked="t")
            dead = Proxy("8.8.8.8", 80, "http", last_checked="t")
            unchecked = Proxy("8.8.4.4", 80, "http")  # precheck failed: last_checked empty
            r1 = update_streaks(path, [alive, dead, unchecked], [alive], max_fail=3)
            self.assertEqual(r1["evicted"], 0)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["http://1.1.1.1:80"]["fail"], 0)
            self.assertEqual(data["http://8.8.8.8:80"]["fail"], 1)
            self.assertNotIn("http://8.8.4.4:80", data)
            update_streaks(path, [dead], [], max_fail=3)
            r3 = update_streaks(path, [dead], [], max_fail=3)
            self.assertEqual(r3["evicted"], 1)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("http://8.8.8.8:80", data)
            # Alive proxy with previous failures is reset and not evicted.
            update_streaks(path, [alive], [alive], max_fail=3)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["http://1.1.1.1:80"]["fail"], 0)


# ---------------------------------------------------------------------------
# End-to-end pipeline test (local fake source, proxy, judge, real target)
# ---------------------------------------------------------------------------

class EndToEndTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_pipeline_with_local_servers(self):
        http_proxy = FakeHttpProxy()
        await http_proxy.start()
        socks_proxy = FakeSocks5Proxy()
        await socks_proxy.start()

        judge_queries = []

        async def judge_handler(request):
            judge_queries.append(request.query_string)
            return web.Response(text="1.1.1.1")  # runner IP differs from proxy exit 8.8.8.8

        judge_runner, judge_port = await start_web(judge_handler)

        async def homepage_handler(request):
            return web.Response(text="<html><head><title>Not a proxy</title></head><body>hi</body></html>",
                                content_type="text/html")

        homepage_runner, homepage_port = await start_web(homepage_handler)
        dead = closed_port()

        async def source_handler(request):
            lines = [
                f"http://127.0.0.1:{http_proxy.port}",
                f"socks5://127.0.0.1:{socks_proxy.port}",
                f"127.0.0.1:{homepage_port}",
                f"127.0.0.1:{dead}",
            ]
            return web.Response(text="\n".join(lines), content_type="text/plain")

        source_runner, source_port = await start_web(source_handler)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "web").mkdir()
            (root / "web" / "index.html").write_text("<html>{{SITE_TITLE}}</html>", encoding="utf-8")
            cfg = Config(
                root=root,
                docs_dir=str(root / "docs"),
                data_dir=str(root / "data"),
                seeds_dir=str(root / "seeds"),
                sources_public=True,
                sources_fofa_endpoints=False,
                sources_fofa_api_catalog=False,
                sources_fofa_pool_hosts=False,
                sources_fofa_providers=False,
                sources_fofa_subscriptions=False,
                sources_fofa_samples=False,
                geo_enabled=False,
                check_https=False,
                precheck=True,
                use_nonce=True,
                drop_transparent=True,
                include_previous=False,
                pool_count=2,
                max_candidates=50,
                fetch_timeout=5,
                validate_timeout=3,
                precheck_timeout=2,
                judge_attempts=1,
                judge_urls=[f"http://127.0.0.1:{judge_port}/ip"],
                https_judge_urls=[],
                real_target_probe=True,
                real_target_urls=["http://real.test/v1/models"],
                real_target_timeout=3,
                direct_ingest=False,
            )
            # Point the public registry at our local source only.
            local_source = Source("Local test source", f"http://127.0.0.1:{source_port}/list", "http", "text", "public")
            args = argparse.Namespace(
                republish_cached=False, limit_sources=None, max_candidates=None, max_alive=None,
                max_geo=None, provider_sample=None, skip_validate=False, skip_geo=False,
                no_precheck=False, no_previous=False, skip_real_target=False, skip_direct=False,
            )
            from src.main import run
            with patch("src.main.build_sources", return_value=[local_source]), \
                 patch("src.scraper.is_public_ip", return_value=True):
                rc = await run(cfg, args)

            self.assertEqual(rc, 0)
            api = root / "docs" / "api" / "v1"
            all_data = json.loads((api / "all.json").read_text(encoding="utf-8"))
            self.assertEqual(all_data["count"], 2)
            self.assertEqual({p["protocol"] for p in all_data["proxies"]}, {"http", "socks5"})
            self.assertTrue(all(p["real_ok"] for p in all_data["proxies"]))
            self.assertEqual((api / "openai.txt").read_text().splitlines().__len__(), 2)
            meta = json.loads((api / "meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["real_verified"], 2)
            self.assertEqual(meta["validation"]["verdicts"].get("not_a_proxy"), 1)
            self.assertEqual(meta["validation"]["real_target"]["ok"], 2)
            self.assertEqual(meta["validation"]["real_target"]["probed"], 2)
            last = json.loads((root / "data" / "last_alive.json").read_text(encoding="utf-8"))
            self.assertEqual(last["count"], 2)
            streaks = json.loads((root / "data" / "streaks.json").read_text(encoding="utf-8"))
            # 2 verified (fail=0) + 1 checked not_a_proxy (fail=1).
            self.assertEqual(len(streaks), 3)
            self.assertEqual(sum(1 for v in streaks.values() if v["fail"] == 0), 2)
            self.assertEqual(sum(1 for v in streaks.values() if v["fail"] == 1), 1)
            # Nonce was used on every proxied judge request as well as the runner check.
            self.assertTrue(any("_pc=" in q for q in judge_queries))

        await source_runner.cleanup()
        await homepage_runner.cleanup()
        await judge_runner.cleanup()
        await http_proxy.stop()
        await socks_proxy.stop()


if __name__ == "__main__":
    unittest.main()
