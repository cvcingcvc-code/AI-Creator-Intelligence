"""Bounded unauthenticated HTTPS reads with explicit redirect and error policies."""

from __future__ import annotations

import ipaddress
import re
import socket
import ssl
import time
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx

from catalog import BULLETINS

NOTICE_FILES = frozenset(
    (s.repository, filename) for s in BULLETINS.values() for filename in (s.chinese, "README.md")
)

TLS = ssl.create_default_context()
MAX_BYTES = 4_000_000
AGENT = "PulsePress/0.2 (+public RSS and open-source metadata)"
# Only these public application and paper links are known to support upgrading old feed HTTP links.
UPGRADE = {
    "arxiv.org",
    "www.arxiv.org",
    "export.arxiv.org",
    "www.ithome.com",
    "www.qbitai.com",
    "www.jiqizhixin.com",
    "news.ycombinator.com",
    "github.com",
    "doi.org",
    "www.producthunt.com",
    "www.microsoft.com",
}
REDIRECTS = {
    "36kr.com": {"www.36kr.com"},
    "blogs.microsoft.com": {"www.microsoft.com"},
    "deepmind.google": {"blog.google"},
    "github.com": {"github.com"},
    "www.36kr.com": {"36kr.com"},
}


def public_url(url, resolve=False):
    if not isinstance(url, str) or len(url) > 4096 or re.search(r"[\x00-\x20\\]", url):
        raise ValueError("链接格式错误")
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username is not None
        or u.password is not None
        or u.port not in (443, None)
    ):
        raise ValueError("仅允许公开 HTTPS 链接")
    try:
        ip = ipaddress.ip_address(u.hostname)
    except ValueError:
        ip = None
    if (
        (ip and not ip.is_global)
        or u.hostname.rstrip(".").lower().endswith((".local", ".localhost"))
        or u.hostname.rstrip(".").lower() == "localhost"
    ):
        raise ValueError("禁止内网地址")
    if resolve:
        addresses = socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError("禁止内网地址")
    host = u.hostname.lower().rstrip(".")
    if ":" in host:
        host = "[" + host + "]"
    # Keep hash routes used as actual page IDs, drop ordinary anchors for dedup.
    fragment = u.fragment if u.fragment.startswith(("/", "!")) or host == "duanyytop.github.io" else ""
    # GitHub's exact-revision plain view anchors are item identifiers.
    if (
        host == "github.com"
        and u.query == "plain=1"
        and (notice := re.fullmatch(r"/([\w.-]+/[\w.-]+)/blob/[0-9a-f]{40}/(.+)", u.path))
        and (notice[1], notice[2]) in NOTICE_FILES
        and re.fullmatch(r"L[1-9]\d{0,5}", u.fragment)
    ):
        fragment = u.fragment
    query = [
        (k, v)
        for k, v in parse_qsl(u.query, keep_blank_values=True)
        if not k.casefold().startswith(("utm_", "fbclid", "gclid", "mc_cid", "mc_eid"))
    ]
    return urlunsplit(
        (
            "https",
            host,
            u.path.rstrip("/"),
            urlencode(query),
            "",
        )
    ) + ("#" + fragment if fragment else "")


def article_url(url, base=None):
    if not isinstance(url, str):
        raise ValueError("缺少链接")
    url = urljoin(base, url.strip()) if base else url.strip()
    u = urlsplit(url)
    if u.scheme == "http" and u.hostname in UPGRADE:
        url = u._replace(scheme="https").geturl()
    canonical = public_url(url)
    u = urlsplit(canonical)
    if u.hostname in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
        match = re.fullmatch(
            r"/(?:abs|pdf|html)/([a-z.-]+/\d{7}|\d{4}\.\d{4,5})(v\d+)?(?:\.pdf)?", u.path, re.I
        )
        if match:
            return "https://arxiv.org/abs/" + match[1] + (match[2] or "")
    return canonical


def safe_label(url):
    # Never persist query parameters in operational logs.
    u = urlsplit(url)
    return u.hostname or ""


class ReadError(Exception):
    def __init__(self, code, reason, retry_after=None):
        super().__init__(reason)
        self.code = code
        self.retry_after = retry_after


def retry_at(value):
    if not value:
        return None
    try:
        if value.strip().isdigit():
            target = datetime.now(timezone.utc) + timedelta(seconds=int(value))
        else:
            target = parsedate_to_datetime(value).astimezone(timezone.utc)
        return target.isoformat(timespec="seconds")
    except (ValueError, OverflowError, TypeError):
        return None


@dataclass
class Document:
    content: bytes
    url: str
    status: int
    headers: dict


class Reader:
    def __init__(self, custom=False, seconds=35):
        self.custom = custom
        self.attempts = []
        self.guard = None
        self.deadline = time.monotonic() + seconds

    def get(self, url, limit=MAX_BYTES, metadata=None, *, prefix=0):
        if prefix and (self.custom or prefix < 1 or prefix > limit):
            raise ValueError("本次读取不允许部分响应")
        start_host = urlsplit(url).hostname
        for _ in range(4):
            start = time.monotonic()
            remaining = self.deadline - start
            if remaining <= 0:
                raise ReadError("timeout", "信息源总读取超时")
            try:
                public_url(url, resolve=self.custom)
            except (ValueError, OSError) as ex:
                raise ReadError("address", "地址不安全或 DNS 解析失败") from ex
            attempt = {"host": safe_label(url)}
            self.attempts.append(attempt)
            try:
                headers = {
                    "User-Agent": AGENT,
                    "Accept": "application/atom+xml, application/rss+xml, application/json, text/html, */*",
                }
                if metadata and metadata.get("url") == url:
                    for field, name in [("etag", "If-None-Match"), ("modified", "If-Modified-Since")]:
                        if metadata.get(field):
                            headers[name] = metadata[field]
                with (
                    self.guard(attempt["host"]) if self.guard else nullcontext(),
                    httpx.stream(
                        "GET",
                        url,
                        verify=TLS,
                        headers=headers,
                        timeout=min(12.0, remaining),
                        follow_redirects=False,
                    ) as r,
                ):
                    status = r.status_code
                    attempt["http"] = status
                    if status in (301, 302, 303, 307, 308):
                        dest = urljoin(url, r.headers.get("location", ""))
                        next_host = urlsplit(dest).hostname
                        if next_host != start_host and (
                            self.custom or next_host not in REDIRECTS.get(start_host, set())
                        ):
                            raise ReadError("redirect", "重定向到未登记的主机")
                        url = dest
                        continue
                    if status == 304 and metadata and metadata.get("url") == url:
                        return Document(b"", url, status, {})
                    if status != 200:
                        reset = retry_at(r.headers.get("Retry-After"))
                        if status == 429 or (status == 403 and r.headers.get("x-ratelimit-remaining") == "0"):
                            if not reset and r.headers.get("x-ratelimit-reset", "").isdigit():
                                try:
                                    reset = datetime.fromtimestamp(
                                        int(r.headers["x-ratelimit-reset"]), timezone.utc
                                    ).isoformat()
                                except (OSError, ValueError, OverflowError):
                                    pass
                            raise ReadError("rate_limit", f"HTTP {status} · 来源限流", reset)
                        code = (
                            "blocked"
                            if status in (401, 403, 451)
                            else "not_found"
                            if status in (404, 410)
                            else "http"
                        )
                        raise ReadError(code, f"HTTP {status}", reset)
                    buf = bytearray()
                    for chunk in r.iter_bytes(65536):
                        if time.monotonic() > self.deadline:
                            raise ReadError("timeout", "信息源总读取超时")
                        if prefix and len(buf) + len(chunk) >= prefix:
                            buf.extend(chunk[: prefix - len(buf)])
                            attempt["sampled"] = True
                            break
                        buf.extend(chunk)
                        if len(buf) > limit:
                            raise ReadError("size", f"响应超过 {limit // 1000} KB")
                    attempt["bytes"] = len(buf)
                    validators = {
                        k: r.headers[h][:500]
                        for k, h in (("etag", "etag"), ("modified", "last-modified"))
                        if h in r.headers
                    }
                    return Document(bytes(buf), url, status, validators)
            except ReadError as exc:
                attempt["error"] = exc.code
                raise
            except httpx.ProxyError as exc:
                if "403" in str(exc):
                    attempt.update(http=403, error="proxy_denied")
                    raise ReadError("proxy_denied", "代理拒绝连接 (403)，请检查云网络允许域名") from exc
                attempt["error"] = "proxy"
                raise ReadError("proxy", "无法连接网络代理") from exc
            except httpx.TimeoutException as exc:
                attempt["error"] = "timeout"
                raise ReadError("timeout", "连接或读取超时") from exc
            except httpx.HTTPError as exc:
                if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                    attempt["error"] = "tls"
                    raise ReadError("tls", "TLS 证书验证失败") from exc
                attempt["error"] = "network"
                raise ReadError("network", "网络连接失败") from exc
            finally:
                attempt["ms"] = int((time.monotonic() - start) * 1000)
        raise ReadError("redirect", "重定向次数超过上限")


def get_bytes(url, custom=False, *, prefix=0, limit=MAX_BYTES):
    return Reader(custom).get(url, prefix=prefix, limit=limit).content
