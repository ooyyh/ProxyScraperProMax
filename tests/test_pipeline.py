"""Offline regressions for source ingestion, candidate coverage and real forwarding."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import aiohttp
from aiohttp import web

from src.config import Config, load_config
from src.exporter import _source_stats, export
from src.main import cap_candidates, dedupe, load_previous, save_last_alive, trim_alive
from src.models import Proxy
from src.network import read_bounded
from src.scraper import Scraper, SourceResult, normalize_protocol, parse_json
from src.sources import Source, PUBLIC_SOURCES, build_public_sources
from src.snapshot import restore_verified_snapshot
from src.validator import Validator, detect_anonymity, extract_exit_ip


class CandidateTests(unittest.TestCase):
    def test_previous_alive_survives_source_popularity_cap(self):
        previous = Proxy('8.8.8.8', 8080, 'http', sources=['previous-run'])
        new = [Proxy(f'1.1.1.{i}', 80, 'http', sources=['mirror ' + str(j) for j in range(5)]) for i in range(1, 30)]
        self.assertIn(previous, cap_candidates(new + [previous], 5))

    def test_protocol_coverage_and_mirror_family_dedup(self):
        rows = [Proxy(f'1.0.0.{i}', 80, 'http', sources=['a', 'b']) for i in range(1, 40)]
        socks = Proxy('8.8.8.8', 1080, 'socks5', sources=['one'])
        self.assertIn(socks, cap_candidates(rows + [socks], 8))
        mirror = Proxy('1.1.1.1', 80, 'http', sources=['a txt', 'a json', 'a other'])
        independent = Proxy('8.8.4.4', 80, 'http', sources=['a', 'b'])
        self.assertEqual(cap_candidates([mirror, independent], 1), [independent])

    def test_http_https_merge_does_not_claim_connect(self):
        rows = dedupe([Proxy('1.1.1.1', 80, 'http', sources=['a']), Proxy('1.1.1.1', 80, 'https', sources=['b'])])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].protocol, 'http')
        self.assertEqual(set(rows[0].sources), {'a', 'b'})
        self.assertFalse(rows[0].https_capable)

    def test_previous_retains_source_attribution(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'previous.json'
            path.write_text(json.dumps({'proxies': [Proxy('1.1.1.1', 80, 'http', sources=['publisher']).to_dict()]}))
            previous = load_previous(path)
            self.assertEqual(set(previous[0].sources), {'publisher', 'previous-run'})
            self.assertFalse(previous[0].is_alive)

    def test_verified_history_is_not_evicted_by_candidate_limit(self):
        previous = [Proxy(f'1.1.1.{i}', 80, 'http', sources=['previous-run']) for i in range(1, 6)]
        new = Proxy('8.8.8.8', 80, 'http', sources=['publisher'])
        self.assertEqual({p.key for p in cap_candidates(previous + [new], 2)}, {p.key for p in previous})

    def test_rolling_cache_keeps_survivors_and_adds_new_nodes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'last_alive.json'
            a = Proxy('1.1.1.1', 80, 'http', sources=['a'])
            b = Proxy('8.8.8.8', 80, 'http', sources=['b'])
            c = Proxy('8.8.4.4', 80, 'http', sources=['c'])
            save_last_alive(path, [a, b], '2026-12-06T00:00:00Z')
            candidates = cap_candidates(dedupe(load_previous(path) + [c]), 3)
            self.assertEqual({p.address for p in candidates}, {a.address, b.address, c.address})
            # Simulate B failing today's check; A survives and C is newly verified.
            survivors = [p for p in candidates if p.address != b.address]
            exported = trim_alive(survivors, 1)
            self.assertEqual(len(exported), 1)
            save_last_alive(path, survivors, '2026-12-06T01:00:00Z')
            next_round = cap_candidates(load_previous(path), 1)
            self.assertEqual({p.address for p in next_round}, {a.address, c.address})

    def test_registry_adds_24_unique_endpoints(self):
        old = {s.url for s in PUBLIC_SOURCES}
        sources = build_public_sources()
        urls = {s.url for s in sources}
        self.assertEqual(len(urls), len(sources))
        # The publisher block contributes 24 endpoints; 2 of them (proxifly
        # raw HTTP/SOCKS5) are now curated directly in PUBLIC_SOURCES for the
        # proxy-pool source port, so 22 are net-new.
        self.assertEqual(len(urls - old), 22)

    def test_json_record_does_not_invent_http_duplicate(self):
        source = Source('json', 'https://example.com', 'auto', 'json')
        rows = parse_json(json.dumps([{'proxy': '1.1.1.1:1080', 'protocol': 'socks5'}]), source, 50)
        self.assertEqual([p.protocol for p in rows], ['socks5'])
        self.assertEqual(normalize_protocol('HTTP, HTTPS / SOCKS5'), ['http', 'https', 'socks5'])

    def test_source_stats_distinguish_http_success_and_usefulness(self):
        source = Source('good', 'https://example.com')
        stats = _source_stats([SourceResult(source, status=200, parsed=2, ok=True, truncated=True)], [Proxy('1.1.1.1', 80, 'http', sources=['good'])])
        self.assertEqual(stats[0]['alive'], 1)
        self.assertTrue(stats[0]['truncated'])

    def test_runtime_settings_match_config(self):
        cfg = load_config(Path(__file__).resolve().parents[1] / 'config.yaml')
        self.assertEqual(cfg.max_candidates, 60000)
        self.assertEqual(cfg.max_alive, 0)
        self.assertEqual(Config().max_alive, 0)
        self.assertEqual(cfg.fetch_max_bytes, 8000000)
        self.assertEqual(cfg.judge_attempts, 2)

    def test_unlimited_export_retains_more_than_5000_nodes(self):
        rows = [Proxy('1.1.1.1', port, 'http') for port in range(1, 6002)]
        self.assertEqual(len(trim_alive(rows, Config().max_alive)), 6001)


class SnapshotTests(unittest.TestCase):
    def snapshot(self):
        checked = '2026-12-06T01:01:00Z'
        proxy = Proxy('1.1.1.1', 80, 'http', speed_ms=25, last_checked=checked)
        cache = {'generated_at': '2026-12-06T01:00:00Z', 'count': 1, 'proxies': [proxy.to_dict()]}
        meta = {'generated_at': cache['generated_at'], 'validation': {'alive': 1, 'retained_for_next_run': 1}}
        return cache, meta

    def test_republish_preserves_original_check_time(self):
        cache, meta = self.snapshot()
        rows = restore_verified_snapshot(cache, meta)
        self.assertEqual(rows[0].to_dict(), cache['proxies'][0])

    def test_republish_rejects_mismatched_or_unverified_snapshots(self):
        for failure in ('generation', 'count', 'skipped', 'timestamp', 'latency'):
            with self.subTest(failure=failure):
                cache, meta = self.snapshot()
                if failure == 'generation':
                    meta['generated_at'] = '2026-12-06T02:00:00Z'
                elif failure == 'count':
                    meta['validation']['retained_for_next_run'] = 2
                elif failure == 'skipped':
                    meta['validation']['skipped'] = True
                elif failure == 'timestamp':
                    cache['proxies'][0]['last_checked'] = ''
                elif failure == 'latency':
                    cache['proxies'][0]['speed_ms'] = 0
                with self.assertRaises(ValueError):
                    restore_verified_snapshot(cache, meta)


class HttpsExportTests(unittest.TestCase):
    def test_https_exports_require_verified_capability_and_preserve_http_scheme(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = Config(root=Path(directory), pool_count=1)
            verified = Proxy('1.1.1.1', 8080, 'http', https_capable=True, last_checked='2026-12-06T06:00:00Z')
            label_only = Proxy('8.8.8.8', 443, 'https')
            plain = Proxy('8.8.4.4', 80, 'http')
            label_only.finalize()
            self.assertFalse(label_only.https_capable)
            export([verified, label_only, plain], [], cfg, {}, '')
            api = cfg.docs_path / 'api' / 'v1'
            payload = json.loads((api / 'https.json').read_text(encoding='utf-8'))
            self.assertEqual(payload['count'], 1)
            self.assertEqual(payload['proxies'], [verified.to_dict()])
            self.assertEqual((api / 'https.txt').read_text(), '1.1.1.1:8080\n')
            self.assertEqual((api / 'https_uri.txt').read_text(), 'http://1.1.1.1:8080\n')
            meta = json.loads((api / 'meta.json').read_text(encoding='utf-8'))
            self.assertEqual(meta['by_protocol']['https'], 1)
            self.assertEqual(meta['pools'][0]['https'], 1)

    def test_empty_https_export_is_valid(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = Config(root=Path(directory), pool_count=1)
            export([Proxy('1.1.1.1', 80, 'http')], [], cfg, {}, '')
            api = cfg.docs_path / 'api' / 'v1'
            self.assertEqual(json.loads((api / 'https.json').read_text())['proxies'], [])
            self.assertEqual((api / 'https_uri.txt').read_text(), '')


class EchoTests(unittest.TestCase):
    def test_strict_echo(self):
        self.assertEqual(extract_exit_ip('8.8.8.8\n'), '8.8.8.8')
        self.assertEqual(extract_exit_ip('{"origin":"8.8.8.8, 1.1.1.1"}'), '8.8.8.8')
        self.assertEqual(extract_exit_ip('<html>Error connecting to 8.8.8.8</html>'), '')
        self.assertEqual(extract_exit_ip('127.0.0.1'), '')
        self.assertEqual(extract_exit_ip('{"error": "8.8.8.8"}'), '')

    def test_anonymity_requires_echoed_request_headers(self):
        self.assertEqual(detect_anonymity('8.8.8.8', '1.1.1.1', None), 'unknown')
        self.assertEqual(detect_anonymity('8.8.8.8', '', {}), 'unknown')
        self.assertEqual(detect_anonymity('8.8.8.8', '1.1.1.1', {}), 'elite')
        self.assertEqual(detect_anonymity('8.8.8.8', '1.1.1.1', {'Via': 'proxy'}), 'anonymous')
        self.assertEqual(detect_anonymity('8.8.8.8', '1.1.1.1', {'X-Forwarded-For': '1.1.1.1'}), 'transparent')


class NetworkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.runners = []

    async def asyncTearDown(self):
        for runner in self.runners:
            await runner.cleanup()

    async def serve(self, handler):
        app = web.Application()
        app.router.add_route('*', '/{path:.*}', handler)
        runner = web.AppRunner(app)
        await runner.setup()
        self.runners.append(runner)
        site = web.TCPSite(runner, '127.0.0.1', 0)
        await site.start()
        return site._server.sockets[0].getsockname()[1]

    async def test_delayed_source_chunks_are_not_lost(self):
        async def handler(request):
            response = web.StreamResponse(headers={'Content-Type': 'application/json'})
            await response.prepare(request)
            await response.write(b'[{"ip":"1.1.1.1","port":80},')
            await asyncio.sleep(.04)
            await response.write(b'{"ip":"8.8.8.8","port":8080}]')
            await response.write_eof()
            return response
        port = await self.serve(handler)
        source = Source('chunked', f'http://127.0.0.1:{port}/', 'http', 'json')
        scraper = Scraper(Config(), [source])
        rows, results = await scraper.run()
        self.assertEqual(len(rows), 2)
        self.assertFalse(results[0].truncated)

    async def test_response_bound(self):
        async def handler(request):
            return web.Response(body=b'x' * 100)
        port = await self.serve(handler)
        async with aiohttp.ClientSession() as session:
            async with session.get(f'http://127.0.0.1:{port}') as response:
                data, truncated = await read_bounded(response.content, 10)
        self.assertEqual(data, b'x' * 10)
        self.assertTrue(truncated)

    async def test_delayed_echo_is_accepted_and_html_is_rejected(self):
        async def handler(request):
            if request.path == '/invalid':
                return web.Response(text='<html>8.8.8.8</html>')
            response = web.StreamResponse()
            await response.prepare(request)
            await response.write(b'{"ip":')
            await asyncio.sleep(.04)
            await response.write(b'"8.8.8.8"}')
            await response.write_eof()
            return response
        port = await self.serve(handler)
        validator = Validator(Config())
        async with aiohttp.ClientSession() as session:
            good = await validator._probe(session, f'http://127.0.0.1:{port}/')
            bad = await validator._probe(session, f'http://127.0.0.1:{port}/invalid')
        self.assertEqual(good[0], '8.8.8.8')
        self.assertEqual(bad[3], 'invalid_echo')

    async def test_http_connect_fallback(self):
        validator = Validator(Config(judge_urls=['http://echo.test'], https_judge_urls=['https://echo.test']))
        validator._probe = AsyncMock(side_effect=[('', 0, None, 'http_403'), ('8.8.8.8', 25, None, '')])
        proxy = Proxy('1.1.1.1', 80, 'http')
        await validator._check_http(proxy, None, asyncio.Semaphore(1))
        self.assertTrue(proxy.is_alive)
        self.assertTrue(proxy.https_capable)
        self.assertEqual(validator.stats['https_only'], 1)
        self.assertEqual(proxy.speed_ms, 25)

    async def test_http_proxy_forwards_echo(self):
        async def handler(request):
            return web.Response(text='8.8.8.8')
        port = await self.serve(handler)
        validator = Validator(Config(check_https=False, judge_urls=['http://echo.example/ip']))
        proxy = Proxy('127.0.0.1', port, 'http')
        async with aiohttp.ClientSession() as session:
            await validator._check_http(proxy, session, asyncio.Semaphore(1))
        self.assertTrue(proxy.is_alive)
        self.assertGreater(proxy.speed_ms, 0)

    async def test_socks5_handshake_and_forwarding(self):
        async def handler(reader, writer):
            try:
                version, count = await reader.readexactly(2)
                self.assertEqual(version, 5)
                await reader.readexactly(count)
                writer.write(b'\x05\x00')
                await writer.drain()
                request = await reader.readexactly(4)
                if request[3] == 3:
                    length = (await reader.readexactly(1))[0]
                    await reader.readexactly(length)
                else:
                    await reader.readexactly(4 if request[3] == 1 else 16)
                await reader.readexactly(2)
                writer.write(b'\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x50')
                await writer.drain()
                await reader.readuntil(b'\r\n\r\n')
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 7\r\nConnection: close\r\n\r\n8.8.8.8')
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        try:
            port = server.sockets[0].getsockname()[1]
            validator = Validator(Config(check_https=False, judge_urls=['http://echo.example/ip']))
            proxy = await validator._check_socks(Proxy('127.0.0.1', port, 'socks5'), asyncio.Semaphore(1))
            self.assertTrue(proxy.is_alive)
            self.assertGreater(proxy.speed_ms, 0)
        finally:
            server.close()
            await server.wait_closed()

    async def test_stale_https_claim_is_retested(self):
        validator = Validator(Config(judge_urls=['http://echo.test'], https_judge_urls=['https://echo.test']))
        validator._probe = AsyncMock(side_effect=[('8.8.8.8', 30, None, ''), ('', 0, None, 'tls_error')])
        proxy = Proxy('1.1.1.1', 80, 'http', https_capable=True, is_alive=True, speed_ms=2)
        await validator._check_http(proxy, None, asyncio.Semaphore(1))
        self.assertTrue(proxy.is_alive)
        self.assertFalse(proxy.https_capable)
        self.assertEqual(proxy.speed_ms, 30)

    async def test_tcp_check_deduplicates_protocols_and_recovers(self):
        validator = Validator(Config(precheck_retry_limit=1))
        validator._tcp_ok = AsyncMock(side_effect=[False, True])
        rows = [Proxy('1.1.1.1', 80, p, sources=['previous-run']) for p in ['http', 'socks5']]
        result = await validator.precheck(rows)
        self.assertEqual(len(result), 2)
        self.assertEqual(validator._tcp_ok.await_count, 2)
        self.assertEqual(validator.stats['precheck_recovered'], 1)

    async def test_retry_recovers_transient_failure_and_counts_stages(self):
        validator = Validator(Config(precheck=False, check_https=False, judge_urls=['http://echo.test'], validate_retry_limit=1))
        validator.get_runner_ip = AsyncMock(return_value='1.1.1.1')
        validator._probe = AsyncMock(side_effect=[('', 0, None, 'timeout'), ('8.8.8.8', 5, None, '')])
        result = await validator.validate([Proxy('8.8.4.4', 80, 'http')])
        self.assertEqual(len(result), 1)
        self.assertEqual(validator.stats['retried'], 1)
        self.assertEqual(validator.stats['recovered'], 1)
        self.assertEqual(validator.stats['checked'], validator.stats['alive'] + validator.stats['dead'])
        self.assertEqual(validator.stats['candidates'], validator.stats['checked'] + validator.stats['precheck_failed'])


if __name__ == '__main__':
    unittest.main()
