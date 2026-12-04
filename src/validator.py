"""Proxy liveness, speed and anonymity validation."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import random
import re
import time
from datetime import datetime, timezone

import aiohttp
from aiohttp import ClientTimeout, TCPConnector

from .config import Config
from .models import Proxy

IP_TOKEN_RE = re.compile(r"[0-9a-fA-F:.]+")
LEAK_HEADERS = {
    "via",
    "x-forwarded-for",
    "forwarded",
    "proxy-agent",
    "proxy-connection",
    "x-proxy-id",
    "x-real-ip",
}

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
]


def _valid_ip(value: str) -> str:
    value = value.strip().strip("[]").rstrip(".")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return ""


def extract_exit_ip(text: str) -> str:
    text = text.strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            for key in ("origin", "query", "ip", "IP"):
                value = obj.get(key)
                if isinstance(value, str):
                    for token in re.split(r"[\s,]+", value):
                        ip = _valid_ip(token)
                        if ip:
                            return ip
    except Exception:
        pass
    for match in IP_TOKEN_RE.finditer(text):
        ip = _valid_ip(match.group(0))
        if ip:
            return ip
    return ""


def detect_anonymity(exit_ip: str, runner_ip: str, headers: dict) -> str:
    if exit_ip and runner_ip and exit_ip == runner_ip:
        return "transparent"
    if any(name.lower() in LEAK_HEADERS for name in headers):
        return "anonymous"
    return "elite"


class Validator:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.runner_ip = ""
        self.stats: dict = {
            "candidates": 0,
            "prechecked": 0,
            "checked": 0,
            "alive": 0,
            "dead": 0,
            "duration_seconds": 0,
        }

    async def get_runner_ip(self, session: aiohttp.ClientSession) -> str:
        urls = [
            "http://checkip.amazonaws.com",
            "https://icanhazip.com",
            "https://ifconfig.me/ip",
            "http://httpbin.org/ip",
            "http://ip-api.com/json",
        ]
        for url in urls:
            try:
                async with session.get(url, timeout=ClientTimeout(total=10), ssl=False) as resp:
                    if resp.status != 200:
                        continue
                    body = (await resp.content.read(4096)).decode("utf-8", "replace")
                    ip = extract_exit_ip(body)
                    if ip:
                        return ip
            except Exception:
                continue
        return ""

    async def _tcp_ok(self, proxy: Proxy, sem: asyncio.Semaphore) -> bool:
        async with sem:
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(proxy.ip, proxy.port),
                    timeout=self.cfg.precheck_timeout,
                )
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
                return True
            except Exception:
                return False

    async def precheck(self, proxies: list[Proxy]) -> list[Proxy]:
        sem = asyncio.Semaphore(self.cfg.precheck_concurrency)
        tasks = [self._tcp_ok(p, sem) for p in proxies]
        results = await asyncio.gather(*tasks)
        alive = [p for p, ok in zip(proxies, results) if ok]
        print(
            f"[precheck] {len(alive):,}/{len(proxies):,} TCP-reachable",
            flush=True,
        )
        self.stats["prechecked"] = len(alive)
        return alive

    async def _check_http(
        self, proxy: Proxy, session: aiohttp.ClientSession, sem: asyncio.Semaphore
    ) -> Proxy:
        proxy_url = f"http://{proxy.ip}:{proxy.port}"
        async with sem:
            for judge in self.cfg.judge_urls:
                start = time.monotonic()
                try:
                    async with session.get(
                        judge,
                        proxy=proxy_url,
                        timeout=ClientTimeout(total=self.cfg.validate_timeout),
                        headers={"User-Agent": random.choice(USER_AGENTS)},
                        ssl=False,
                    ) as resp:
                        raw = await resp.content.read(8192)
                        if resp.status != 200 or not raw:
                            continue
                        elapsed = (time.monotonic() - start) * 1000
                        body = raw.decode(resp.charset or "utf-8", errors="replace")
                        proxy.is_alive = True
                        proxy.speed_ms = elapsed
                        if self.cfg.anonymity:
                            exit_ip = extract_exit_ip(body)
                            proxy.anonymity = detect_anonymity(exit_ip, self.runner_ip, dict(resp.headers))

                        if self.cfg.check_https and not proxy.https_capable:
                            for https_judge in self.cfg.https_judge_urls:
                                try:
                                    async with session.get(
                                        https_judge,
                                        proxy=proxy_url,
                                        timeout=ClientTimeout(total=self.cfg.validate_timeout),
                                        headers={"User-Agent": random.choice(USER_AGENTS)},
                                        ssl=False,
                                    ) as https_resp:
                                        if https_resp.status == 200:
                                            https_body = await https_resp.content.read(1024)
                                            if https_body:
                                                proxy.https_capable = True
                                                break
                                except Exception:
                                    continue
                        return proxy
                except Exception:
                    continue
        proxy.is_alive = False
        return proxy

    async def _check_socks(
        self, proxy: Proxy, sem: asyncio.Semaphore
    ) -> Proxy:
        async with sem:
            try:
                from aiohttp_socks import ProxyConnector, ProxyType
            except ImportError:
                # Without a SOCKS client we can still report TCP liveness.
                proxy.is_alive = True
                proxy.speed_ms = 0
                return proxy

            proxy_type = ProxyType.SOCKS4 if proxy.protocol == "socks4" else ProxyType.SOCKS5
            for judge in self.cfg.judge_urls:
                start = time.monotonic()
                try:
                    connector = ProxyConnector(
                        proxy_type=proxy_type,
                        host=proxy.ip,
                        port=proxy.port,
                        rdns=True,
                    )
                    async with aiohttp.ClientSession(
                        connector=connector,
                        timeout=ClientTimeout(total=self.cfg.validate_timeout),
                    ) as session:
                        async with session.get(
                            judge,
                            timeout=ClientTimeout(total=self.cfg.validate_timeout),
                            headers={"User-Agent": random.choice(USER_AGENTS)},
                            ssl=False,
                        ) as resp:
                            raw = await resp.content.read(8192)
                            if resp.status != 200 or not raw:
                                continue
                            elapsed = (time.monotonic() - start) * 1000
                            body = raw.decode(resp.charset or "utf-8", errors="replace")
                            proxy.is_alive = True
                            proxy.speed_ms = elapsed
                            if self.cfg.anonymity:
                                exit_ip = extract_exit_ip(body)
                                proxy.anonymity = detect_anonymity(exit_ip, self.runner_ip, dict(resp.headers))
                            return proxy
                except Exception:
                    continue
            proxy.is_alive = False
            return proxy

    async def validate(self, proxies: list[Proxy]) -> list[Proxy]:
        self.stats["candidates"] = len(proxies)
        started = time.monotonic()

        if not proxies:
            self.stats["duration_seconds"] = 0
            return []

        connector = TCPConnector(limit=self.cfg.validate_concurrency, ssl=False)
        timeout = ClientTimeout(total=self.cfg.validate_timeout)

        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            self.runner_ip = await self.get_runner_ip(session)
            print(f"[validate] runner IP: {self.runner_ip or 'unknown'}", flush=True)

            if self.cfg.precheck:
                proxies = await self.precheck(proxies)
            self.stats["checked"] = len(proxies)

            http_sem = asyncio.Semaphore(self.cfg.validate_concurrency)
            socks_sem = asyncio.Semaphore(self.cfg.socks_concurrency)
            tasks = []
            for proxy in proxies:
                if proxy.protocol in ("socks4", "socks5"):
                    tasks.append(asyncio.create_task(self._check_socks(proxy, socks_sem)))
                else:
                    tasks.append(asyncio.create_task(self._check_http(proxy, session, http_sem)))

            alive: list[Proxy] = []
            dead = 0
            done = 0
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

            for future in asyncio.as_completed(tasks):
                proxy = await future
                done += 1
                proxy.last_checked = now
                if proxy.is_alive:
                    alive.append(proxy)
                else:
                    dead += 1
                if done % 250 == 0 or done == len(tasks):
                    elapsed = time.monotonic() - started
                    print(
                        f"[validate] {done:,}/{len(tasks):,} | alive={len(alive):,} "
                        f"dead={dead:,} | {elapsed:.0f}s",
                        flush=True,
                    )

        # Sort by speed; the CLI applies a diversity-aware trim afterwards.
        alive.sort(key=lambda p: (p.speed_ms if p.speed_ms > 0 else float("inf"), p.address))

        self.stats["alive"] = len(alive)
        self.stats["dead"] = dead
        self.stats["duration_seconds"] = round(time.monotonic() - started, 1)
        print(
            f"[validate] done | alive={len(alive):,} dead={dead:,} "
            f"in {self.stats['duration_seconds']}s",
            flush=True,
        )
        return alive
