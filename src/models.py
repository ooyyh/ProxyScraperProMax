"""Proxy data model and shared constants."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import quote

KIND_RESIDENTIAL = "residential"
KIND_DATACENTER = "datacenter"
KIND_MOBILE = "mobile"
KIND_UNKNOWN = "unknown"

KINDS = [KIND_RESIDENTIAL, KIND_DATACENTER, KIND_MOBILE, KIND_UNKNOWN]
PROTOCOLS = ["http", "https", "socks4", "socks5"]
ANONYMITY_LEVELS = ["elite", "anonymous", "transparent", "unknown"]


@dataclass
class Proxy:
    ip: str
    port: int
    protocol: str
    source: str = ""
    sources: list[str] = field(default_factory=list)
    username: str = ""
    password: str = ""

    # Geo / ownership
    country: str = ""
    country_code: str = ""
    city: str = ""
    isp: str = ""
    org: str = ""
    asn: str = ""
    asname: str = ""
    hosting: bool | None = None
    mobile: bool = False
    proxy_flag: bool = False

    # Classification
    kind: str = KIND_UNKNOWN
    anonymity: str = "unknown"

    # Health
    speed_ms: float = 0.0
    speed_tier: str = "unknown"
    is_alive: bool = False
    last_checked: str = ""
    https_capable: bool = False

    # Strict verification evidence (proxy-pool style)
    verdict: str = "unknown"
    ok_count: int = 0
    fail_streak: int = 0
    real_ok: bool | None = None
    real_status: str = ""
    real_checked: str = ""
    real_tls: bool = False   # real-target success was over https:// (proves TLS)
    web_tls: bool = False    # HTTPS echo judge succeeded (normal website usable)

    # Pool routing
    pool: int = 0

    # Metadata supplied by the source (used when geo lookup is unavailable)
    meta_country_code: str = ""
    meta_country: str = ""
    meta_city: str = ""
    meta_org: str = ""
    meta_isp: str = ""
    meta_asn: str = ""

    @property
    def address(self) -> str:
        return f"{self.ip}:{self.port}"

    @property
    def hostport(self) -> str:
        return f"{self.ip}:{self.port}"

    @property
    def endpoint(self) -> str:
        """host:port with optional user:pass@ credentials (no scheme)."""
        if self.username:
            user = quote(self.username, safe="")
            pwd = quote(self.password or "", safe="")
            return f"{user}:{pwd}@{self.ip}:{self.port}"
        return f"{self.ip}:{self.port}"

    @property
    def proxy_url(self) -> str:
        """Proxy URL suitable for aiohttp's ``proxy=`` argument (always http://)."""
        if self.protocol in ("socks4", "socks5"):
            return f"{self.protocol}://{self.endpoint}"
        return f"http://{self.endpoint}"

    @property
    def url(self) -> str:
        return f"{self.protocol}://{self.endpoint}"

    @property
    def key(self) -> tuple[str, int, str]:
        return (self.ip, self.port, self.protocol)

    @property
    def usable(self) -> bool:
        """Normal-website usable: HTTPS traffic was proven through the proxy
        (CONNECT+TLS for HTTP proxies, HTTPS echo judge or HTTPS real target
        for SOCKS). OpenAI usability is tracked separately via ``real_ok``."""
        return self.https_capable or self.web_tls or self.real_tls

    @property
    def openai_ok(self) -> bool:
        """OpenAI-usable group: real target answered HTTP 200/401."""
        return self.real_ok is True

    def add_source(self, name: str) -> None:
        if not name:
            return
        if not self.sources:
            if self.source:
                self.sources.append(self.source)
            else:
                self.source = name
        if name not in self.sources:
            self.sources.append(name)

    def merge_meta(self, other: "Proxy") -> None:
        # Authenticated feeds (Webshare) may share ip:port with a free list
        # entry; never lose the credentials during dedupe.
        if not self.username and other.username:
            self.username = other.username
            self.password = other.password
        for attr in (
            "country", "country_code", "city", "isp", "org", "asn", "asname",
            "meta_country_code", "meta_country", "meta_city", "meta_org",
            "meta_isp", "meta_asn",
        ):
            if not getattr(self, attr) and getattr(other, attr):
                setattr(self, attr, getattr(other, attr))
        if self.hosting is None and other.hosting is not None:
            self.hosting = other.hosting
        if not self.mobile and other.mobile:
            self.mobile = other.mobile
        if self.anonymity == "unknown" and other.anonymity != "unknown":
            self.anonymity = other.anonymity

    def finalize(self) -> None:
        """Normalize country codes and derive the speed tier."""
        cc = (self.country_code or self.meta_country_code or "").strip().upper()
        self.country_code = cc if len(cc) == 2 and cc.isalpha() else "ZZ"
        if not self.country:
            self.country = self.meta_country or ("Unknown" if self.country_code == "ZZ" else self.country_code)
        if not self.city:
            self.city = self.meta_city
        if not self.org:
            self.org = self.meta_org
        if not self.isp:
            self.isp = self.meta_isp
        if not self.asn:
            self.asn = self.meta_asn

        if self.speed_ms and self.speed_ms > 0:
            if self.speed_ms < 1000:
                self.speed_tier = "fast"
            elif self.speed_ms < 3000:
                self.speed_tier = "medium"
            else:
                self.speed_tier = "slow"
        else:
            self.speed_tier = "unknown"

    def to_dict(self) -> dict:
        return {
            "ip": self.ip,
            "port": self.port,
            "protocol": self.protocol,
            "address": self.address,
            "username": self.username,
            "password": self.password,
            "verdict": self.verdict,
            "ok_count": self.ok_count,
            "fail_streak": self.fail_streak,
            "real_ok": self.real_ok,
            "real_status": self.real_status,
            "real_checked": self.real_checked,
            "real_tls": self.real_tls,
            "web_tls": self.web_tls,
            "usable": self.usable,
            "openai_ok": self.openai_ok,
            "country": self.country,
            "country_code": self.country_code,
            "city": self.city,
            "isp": self.isp,
            "org": self.org,
            "asn": self.asn,
            "asname": self.asname,
            "kind": self.kind,
            "hosting": self.hosting,
            "mobile": self.mobile,
            "proxy_flag": self.proxy_flag,
            "anonymity": self.anonymity,
            "speed_ms": round(self.speed_ms, 1),
            "speed_tier": self.speed_tier,
            "last_checked": self.last_checked,
            "https_capable": self.https_capable,
            "pool": self.pool,
            "sources": self.sources or ([self.source] if self.source else []),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Proxy":
        proxy = cls(
            ip=data.get("ip", ""),
            port=int(data.get("port", 0)),
            protocol=data.get("protocol", "http"),
            source=(data.get("sources") or [""])[0] if data.get("sources") else "",
            sources=list(data.get("sources") or []),
            username=str(data.get("username", "") or ""),
            password=str(data.get("password", "") or ""),
        )
        if data.get("verdict"):
            proxy.verdict = str(data["verdict"])
        proxy.ok_count = int(data.get("ok_count", 0) or 0)
        proxy.fail_streak = int(data.get("fail_streak", 0) or 0)
        if "real_ok" in data and data["real_ok"] is not None:
            proxy.real_ok = bool(data["real_ok"])
        proxy.real_status = str(data.get("real_status", "") or "")
        proxy.real_checked = str(data.get("real_checked", "") or "")
        proxy.real_tls = bool(data.get("real_tls", False))
        proxy.web_tls = bool(data.get("web_tls", False))
        for attr in (
            "country", "country_code", "city", "isp", "org", "asn", "asname",
            "kind", "anonymity", "speed_tier", "last_checked",
        ):
            if attr in data and data[attr] is not None:
                setattr(proxy, attr, data[attr])
        proxy.hosting = data.get("hosting")
        proxy.mobile = bool(data.get("mobile", False))
        proxy.proxy_flag = bool(data.get("proxy_flag", False))
        proxy.speed_ms = float(data.get("speed_ms", 0) or 0)
        proxy.is_alive = bool(data.get("is_alive", True))
        proxy.https_capable = bool(data.get("https_capable", False))
        proxy.pool = int(data.get("pool", 0) or 0)
        return proxy
