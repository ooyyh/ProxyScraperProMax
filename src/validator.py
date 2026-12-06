"""Validate actual proxy forwarding, with judge fallback and bounded retries."""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import re
import time
from collections import Counter
from datetime import datetime, timezone

import aiohttp
from aiohttp import ClientTimeout, TCPConnector

from .config import Config
from .models import Proxy
from .network import read_bounded

LEAK_HEADERS = {'via', 'x-forwarded-for', 'forwarded', 'proxy-agent', 'proxy-connection', 'x-proxy-id', 'x-real-ip'}
USER_AGENT = 'ProxyScraperProMax/2.0 (+https://github.com/ooyyh/ProxyScraperProMax)'


def _valid_ip(value: str) -> str:
    try:
        address = ipaddress.ip_address(value.strip().strip('[]'))
        return str(address) if address.is_global else ''
    except ValueError:
        return ''


def extract_exit_ip(text: str) -> str:
    """Accept an IP echo, never an IP embedded in a login/error/advertisement page."""
    text = text.strip()
    plain = _valid_ip(text)
    if plain:
        return plain
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return ''
    if isinstance(obj, dict):
        for key in ('origin', 'query', 'ip', 'IP'):
            value = obj.get(key)
            if isinstance(value, str):
                for token in re.split(r'[\s,]+', value):
                    ip = _valid_ip(token)
                    if ip:
                        return ip
    return ''


def detect_anonymity(exit_ip: str, runner_ip: str, headers: dict | None) -> str:
    if exit_ip and runner_ip and exit_ip == runner_ip:
        return 'transparent'
    # Only headers echoed by the judge describe the forwarded request. Response
    # headers alone cannot prove anonymity; do not invent an "elite" label.
    if headers is None or not runner_ip:
        return 'unknown'
    values = ' '.join(str(value) for value in headers.values())
    if runner_ip in values:
        return 'transparent'
    if any(name.lower() in LEAK_HEADERS for name in headers):
        return 'anonymous'
    return 'elite'


class Validator:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.runner_ip = ''
        self.failures: Counter = Counter()
        self.transient: set[tuple] = set()
        self.judge_stats: dict[str, Counter] = {}
        self.http_judges = list(cfg.judge_urls)
        self.https_judges = list(cfg.https_judge_urls)
        self.stats = {
            'candidates': 0, 'prechecked': 0, 'checked': 0, 'alive': 0,
            'dead': 0, 'precheck_failed': 0, 'precheck_retried': 0,
            'precheck_recovered': 0, 'retried': 0, 'recovered': 0,
            'https_only': 0, 'duration_seconds': 0,
        }

    @staticmethod
    def _reset(proxy: Proxy) -> None:
        proxy.is_alive = False
        proxy.speed_ms = 0
        proxy.speed_tier = 'unknown'
        proxy.https_capable = False
        proxy.anonymity = 'unknown'

    def _judges(self, proxy: Proxy, urls: list[str], retry: bool = False) -> list[str]:
        if not urls:
            return []
        offset = int.from_bytes(hashlib.sha256(proxy.address.encode()).digest()[:4], 'big') % len(urls)
        if retry:
            offset = (offset + self.cfg.judge_attempts) % len(urls)
        rotated = (urls + urls)[offset:offset + len(urls)]
        if not retry:
            health = self.stats.get('judge_health', {})
            rotated.sort(key=lambda url: not health.get(url, True))
        return rotated[:min(self.cfg.judge_attempts, len(urls))]

    async def _probe(self, session: aiohttp.ClientSession, url: str, proxy_url: str | None = None, timeout: float | None = None) -> tuple[str, float, dict | None, str]:
        started = time.monotonic()
        error = ''
        stats = self.judge_stats.setdefault(url, Counter())
        stats['attempts'] += 1
        try:
            async with session.get(
                url, proxy=proxy_url, timeout=ClientTimeout(total=timeout or self.cfg.validate_timeout),
                headers={'User-Agent': USER_AGENT}, allow_redirects=False,
            ) as response:
                if response.status != 200:
                    error = 'http_' + str(response.status)
                else:
                    raw, truncated = await read_bounded(response.content, 8192)
                    body = raw.decode('utf-8', 'replace')
                    exit_ip = '' if truncated else extract_exit_ip(body)
                    if exit_ip:
                        try:
                            payload = json.loads(body)
                            headers = payload.get('headers') if isinstance(payload, dict) else None
                            if not isinstance(headers, dict):
                                headers = None
                        except ValueError:
                            headers = None
                        stats['success'] += 1
                        return exit_ip, (time.monotonic() - started) * 1000, headers, ''
                    error = 'invalid_echo'
        except asyncio.TimeoutError:
            error = 'timeout'
        except (aiohttp.ClientSSLError, aiohttp.ServerFingerprintMismatch):
            error = 'tls_error'
        except Exception as exc:
            error = type(exc).__name__
        stats[error] += 1
        self.failures[error] += 1
        return '', 0, None, error

    async def get_runner_ip(self, session: aiohttp.ClientSession) -> str:
        # Advisory health check spreads load and moves broken judges to the end.
        urls = list(dict.fromkeys(self.http_judges + self.https_judges))
        results = await asyncio.gather(*(self._probe(session, url, timeout=8) for url in urls))
        health = {url: bool(result[0]) for url, result in zip(urls, results)}
        self.stats['judge_health'] = health
        self.http_judges.sort(key=lambda url: not health.get(url, False))
        self.https_judges.sort(key=lambda url: not health.get(url, False))
        return next((result[0] for result in results if result[0]), '')

    async def _tcp_ok(self, proxy: Proxy, sem: asyncio.Semaphore, retry: bool = False) -> bool:
        async with sem:
            writer = None
            try:
                _, writer = await asyncio.wait_for(
                    asyncio.open_connection(proxy.ip, proxy.port),
                    timeout=self.cfg.precheck_timeout * (1.5 if retry else 1),
                )
                return True
            except (OSError, asyncio.TimeoutError):
                return False
            finally:
                if writer:
                    writer.close()
                    try:
                        await asyncio.wait_for(writer.wait_closed(), timeout=1)
                    except (OSError, asyncio.TimeoutError):
                        pass

    async def precheck(self, proxies: list[Proxy]) -> list[Proxy]:
        # HTTP and SOCKS variants at one address need just one TCP connection.
        endpoints = {p.address: p for p in proxies}
        sem = asyncio.Semaphore(self.cfg.precheck_concurrency)
        values = list(endpoints.values())
        checks = await asyncio.gather(*(self._tcp_ok(p, sem) for p in values))
        reachable = {p.address for p, ok in zip(values, checks) if ok}
        preferred = {p.address for p in proxies if 'previous-run' in p.sources or len(p.sources) >= 3}
        retry = [p for p in values if p.address not in reachable and p.address in preferred][:self.cfg.precheck_retry_limit]
        self.stats['precheck_retried'] = len(retry)
        if retry:
            slow = asyncio.Semaphore(max(1, self.cfg.precheck_concurrency // 4))
            checks = await asyncio.gather(*(self._tcp_ok(p, slow, True) for p in retry))
            recovered = {p.address for p, ok in zip(retry, checks) if ok}
            reachable.update(recovered)
            self.stats['precheck_recovered'] = len(recovered)
        result = [p for p in proxies if p.address in reachable]
        self.stats['prechecked'] = len(result)
        self.stats['precheck_failed'] = len(proxies) - len(result)
        print(f'[precheck] {len(result):,}/{len(proxies):,} reachable | recovered={self.stats["precheck_recovered"]}', flush=True)
        return result

    def _mark_alive(self, proxy: Proxy, result: tuple) -> None:
        exit_ip, latency, headers, _ = result
        proxy.is_alive = True
        proxy.speed_ms = latency
        proxy.anonymity = detect_anonymity(exit_ip, self.runner_ip, headers) if self.cfg.anonymity else 'unknown'

    async def _check_http(self, proxy: Proxy, session: aiohttp.ClientSession, sem: asyncio.Semaphore, retry: bool = False) -> Proxy:
        self._reset(proxy)
        proxy_url = 'http://' + proxy.address
        async with sem:
            for judge in self._judges(proxy, self.http_judges, retry):
                result = await self._probe(session, judge, proxy_url, self.cfg.validate_timeout * (1.5 if retry else 1))
                if result[0]:
                    self._mark_alive(proxy, result)
                    break
                if result[3] in ('timeout', 'http_429', 'http_502', 'http_503', 'ServerDisconnectedError'):
                    self.transient.add(proxy.key)
            http_ok = proxy.is_alive
            # CONNECT can succeed even when the proxy blocks plain HTTP.
            if self.cfg.check_https:
                for judge in self._judges(proxy, self.https_judges, retry):
                    result = await self._probe(session, judge, proxy_url, self.cfg.validate_timeout * (1.5 if retry else 1))
                    if result[0]:
                        if not http_ok:
                            self._mark_alive(proxy, result)
                            self.stats['https_only'] += 1
                        proxy.https_capable = True
                        break
                    if result[3] in ('timeout', 'http_429', 'http_502', 'http_503', 'ServerDisconnectedError'):
                        self.transient.add(proxy.key)
        proxy.last_checked = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        return proxy

    async def _check_socks(self, proxy: Proxy, sem: asyncio.Semaphore, retry: bool = False) -> Proxy:
        self._reset(proxy)
        async with sem:
            try:
                from aiohttp_socks import ProxyConnector, ProxyType
            except ImportError as exc:
                raise RuntimeError('aiohttp-socks is required: refusing to publish unverified SOCKS proxies') from exc
            proxy_type = ProxyType.SOCKS4 if proxy.protocol == 'socks4' else ProxyType.SOCKS5
            judges = self._judges(proxy, self.http_judges, retry)
            if self.cfg.check_https:
                judges += self._judges(proxy, self.https_judges, retry)
            for judge in judges:
                connector = ProxyConnector(proxy_type=proxy_type, host=proxy.ip, port=proxy.port, rdns=True)
                async with aiohttp.ClientSession(connector=connector) as session:
                    result = await self._probe(session, judge, timeout=self.cfg.validate_timeout * (1.5 if retry else 1))
                if result[0]:
                    self._mark_alive(proxy, result)
                    # https_capable denotes HTTP CONNECT in the existing API,
                    # not TLS tunneled through a SOCKS transport.
                    break
                if result[3] in ('timeout', 'http_429', 'http_502', 'http_503', 'ServerDisconnectedError', 'ProxyTimeoutError'):
                    self.transient.add(proxy.key)
        proxy.last_checked = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        return proxy

    async def _round(self, proxies: list[Proxy], session: aiohttp.ClientSession, retry: bool = False) -> None:
        factor = 4 if retry else 1
        http_sem = asyncio.Semaphore(max(1, self.cfg.validate_concurrency // factor))
        socks_sem = asyncio.Semaphore(max(1, self.cfg.socks_concurrency // factor))
        # Task creation is bounded by max_candidates; socket concurrency is
        # bounded separately for each protocol and slower on the second pass.
        tasks = [asyncio.create_task(self._check_socks(p, socks_sem, retry) if p.protocol in ('socks4', 'socks5') else self._check_http(p, session, http_sem, retry)) for p in proxies]
        done = alive = 0
        try:
            for future in asyncio.as_completed(tasks):
                proxy = await future
                done += 1
                alive += bool(proxy.is_alive)
                if done % 1000 == 0 or done == len(tasks):
                    print(f'[validate{" retry" if retry else ""}] {done:,}/{len(tasks):,} | alive={alive:,}', flush=True)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def validate(self, proxies: list[Proxy]) -> list[Proxy]:
        started = time.monotonic()
        self.stats['candidates'] = len(proxies)
        if not proxies:
            return []
        # Reset cached claims before any early exit; they cannot survive a failed
        # TCP check or allow old HTTPS capability to bypass today's probe.
        for proxy in proxies:
            if proxy.protocol == 'https':
                proxy.protocol = 'http'
            self._reset(proxy)
        async with aiohttp.ClientSession(connector=TCPConnector(limit=self.cfg.validate_concurrency)) as session:
            self.runner_ip = await self.get_runner_ip(session)
            print(f'[validate] runner IP: {self.runner_ip or "unknown"}', flush=True)
            if self.cfg.precheck:
                proxies = await self.precheck(proxies)
            else:
                self.stats['prechecked'] = len(proxies)
            self.stats['checked'] = len(proxies)
            await self._round(proxies, session)
            retry = [p for p in proxies if not p.is_alive and (p.key in self.transient or 'previous-run' in p.sources)]
            retry.sort(key=lambda p: ('previous-run' not in p.sources, -len(p.sources), p.address))
            retry = retry[:self.cfg.validate_retry_limit]
            self.stats['retried'] = len(retry)
            if retry:
                await self._round(retry, session, True)
                self.stats['recovered'] = sum(p.is_alive for p in retry)
        alive = sorted((p for p in proxies if p.is_alive), key=lambda p: (p.speed_ms, p.address))
        self.stats['alive'] = len(alive)
        self.stats['dead'] = len(proxies) - len(alive)
        self.stats['survival_rate'] = round(len(alive) / self.stats['candidates'], 4)
        self.stats['duration_seconds'] = round(time.monotonic() - started, 1)
        self.stats['failure_attempts'] = dict(self.failures)
        self.stats['judges'] = {url: dict(counts) for url, counts in self.judge_stats.items()}
        print(f'[validate] done | alive={len(alive):,} retry_recovered={self.stats["recovered"]} in {self.stats["duration_seconds"]}s', flush=True)
        return alive
