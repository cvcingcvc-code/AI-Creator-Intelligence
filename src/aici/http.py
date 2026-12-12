"""HTTP 会话：统一 UA、重试、超时、限速，并记录每次请求的真实状态。"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36 AICI-Research/1.0"
)


@dataclass
class FetchLog:
    entries: list[dict[str, Any]] = field(default_factory=list)

    def record(self, url: str, status: str, http: int | None, note: str = "", ms: int = 0):
        self.entries.append(
            {"url": url, "status": status, "http": http, "note": note[:300], "ms": ms}
        )

    def summary(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for e in self.entries:
            out[e["status"]] = out.get(e["status"], 0) + 1
        return out


class Fetcher:
    def __init__(self, timeout: int = 30, retries: int = 2, min_interval: float = 0.8):
        self.timeout = timeout
        self.retries = retries
        self.min_interval = min_interval
        self.log = FetchLog()
        self._s = requests.Session()
        self._s.headers.update(
            {"User-Agent": UA, "Accept": "application/json, application/xml, text/xml, */*"}
        )
        self._last: dict[str, float] = {}

    def _throttle(self, host: str) -> None:
        prev = self._last.get(host)
        if prev is not None:
            gap = time.time() - prev
            if gap < self.min_interval:
                time.sleep(self.min_interval - gap)
        self._last[host] = time.time()

    def get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        as_text: bool = False,
    ) -> Any | None:
        host = url.split("/")[2] if url.count("/") >= 2 else url
        last_err = ""
        for attempt in range(self.retries + 1):
            self._throttle(host)
            t0 = time.time()
            try:
                r = self._s.get(
                    url, params=params, headers=headers or {}, timeout=self.timeout
                )
                ms = int((time.time() - t0) * 1000)
                if r.status_code == 200:
                    self.log.record(url, "PASS", 200, ms=ms)
                    return r.text if as_text else r.json()
                if r.status_code in (403, 429) or r.status_code >= 500:
                    last_err = f"HTTP {r.status_code}"
                    if attempt < self.retries:
                        time.sleep(2 * (attempt + 1))
                        continue
                    self.log.record(url, "BLOCKED" if r.status_code in (403, 429) else "FAIL",
                                    r.status_code, r.text[:200], ms)
                    return None
                self.log.record(url, "FAIL", r.status_code, r.text[:200], ms)
                return None
            except Exception as exc:  # noqa: BLE001
                last_err = str(exc)[:200]
                if attempt < self.retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                self.log.record(url, "FAIL", None, last_err)
                return None
        self.log.record(url, "FAIL", None, last_err)
        return None
