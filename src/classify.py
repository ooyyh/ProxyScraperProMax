"""Residential / datacenter / mobile classification.

Primary signal comes from ip-api's `hosting` and `mobile` flags. When geo data
is unavailable we fall back to ASN/org/ISP keyword heuristics.
"""

from __future__ import annotations

from .models import KIND_DATACENTER, KIND_MOBILE, KIND_RESIDENTIAL, KIND_UNKNOWN

HOSTING_KEYWORDS = (
    "amazon", "aws", "google", "microsoft", "azure", "digitalocean", "linode",
    "ovh", "hetzner", "vultr", "contabo", "alibaba", "aliyun", "tencent",
    "oracle", "cloudflare", "leaseweb", "m247", "datacamp", "choopa",
    "godaddy", "hostinger", "namecheap", "server", "hosting", "cloud", "vps",
    "data center", "datacenter", "colocation", "ioflood", "psychz", "quadranet",
    "frantech", "buyvm", "racknerd", "interserver", "hostwinds", "ionos",
    "akamai", "fastly", "stackpath", "cdn77", "gcore", "scaleway", "upcloud",
    "kamatera", "civo", "linode", "equinix", "coreweave", "runpod", "vast.ai",
    "northflank", "fly.io", "railway", "render", "vercel", "netlify",
    "host", "dedicated", "bare metal", "colocrossing", "wholesale internet",
    "nexril", "sharktech", "serverhub", "hosthatch", "servarica", "pacificrack",
    "alphavps", "greencloud", "cloudsigma", "layershift", "hostdare",
)

RESIDENTIAL_KEYWORDS = (
    "telecom", "telecommunications", "broadband", "cable", "fiber", "fibre",
    "communications", "comcast", "verizon", "at&t", "att", "bt ", "vodafone",
    "orange", "telekom", "chinanet", "china telecom", "china unicom",
    "china mobile", "kddi", "softbank", "ntt", "sk broadband", "kt ",
    "lg u+", "jio", "airtel", "telstra", "optus", "virgin media", "spectrum",
    "cox", "centurylink", "frontier", "windstream", "suddenlink", "mediacom",
    "rogers", "bell", "telus", "shaw", "videotron", "eastlink", "sasktel",
    "charter", "altice", "optimum", "cablevision", "t-mobile", "sprint",
    "viettel", "vnpt", "fpt telecom", "true internet", "ais", "dtac",
    "singtel", "starhub", "maxis", "celcom", "digi", "indihome", "telkom",
    "globe", "pldt", "smart", "converge", "hathway", "act fibernet",
    "excitel", "tikona", "bsnl", "mtnl", "airtel", "reliance jio",
    "deutsche telekom", "telefonica", "proximus", "kpn", "ziggo", "telenet",
    "swisscom", "salt", "sunrise", "free sas", "bouygues", "sfr", "numericable",
    "virgin", "sky broadband", "talktalk", "plusnet", "ee ", "o2 ",
    "three", "giffgaff", "comhem", "telia", "elisa", "dna", "telenor",
    "tele2", "ice", "get", "altibox", "lyse", "telia", "inet",
)

MOBILE_KEYWORDS = (
    "mobile", "cellular", "wireless", "4g", "5g", "lte", "gsm", "umts",
    "t-mobile", "sprint", "verizon wireless", "at&t mobility", "vodafone",
    "orange", "telefonica", "claro", "tim", "vivo", "oi", "movistar",
    "entel", "movil", "cell", "cellco", "mobile network", "mobile broadband",
)


def classify_kind(
    hosting: bool | None,
    mobile: bool,
    org: str = "",
    isp: str = "",
    asname: str = "",
    asn: str = "",
) -> str:
    """Return one of residential / datacenter / mobile / unknown."""
    blob = " ".join(x for x in (org, isp, asname, asn) if x).lower()

    if hosting is True:
        return KIND_DATACENTER
    if mobile is True:
        return KIND_MOBILE
    if hosting is False:
        return KIND_RESIDENTIAL

    if any(k in blob for k in MOBILE_KEYWORDS):
        return KIND_MOBILE
    if any(k in blob for k in HOSTING_KEYWORDS):
        return KIND_DATACENTER
    if any(k in blob for k in RESIDENTIAL_KEYWORDS):
        return KIND_RESIDENTIAL
    return KIND_UNKNOWN
