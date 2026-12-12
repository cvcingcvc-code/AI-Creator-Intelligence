"""来源真实性验证：对情报条目做 HEAD/GET 可达性 + 标题词重合度检查。

判定：
  VERIFIED  — HTTP 200 且页面文本与标题有足够词重合
  REACHABLE — HTTP 200 但词重合不足（可能标题改写 / JS 渲染）
  DEAD      — 404/410
  BLOCKED   — 403/429/超时或需要登录
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from .http import Fetcher

STOP = set(
    """a an the of to in on for and or with is are was were be been being this that these those
    from by as at it its into about after before new how why what when who which will can could
    """.split()
)


def _tokens(s: str) -> set[str]:
    s = re.sub(r"<[^>]+>", " ", s or "").lower()
    return {w for w in re.findall(r"[a-z0-9][a-z0-9\-\.]{2,}", s) if w not in STOP}


def verify_one(f: Fetcher, item: dict[str, Any]) -> dict[str, Any]:
    url = item.get("url") or ""
    host = (urlparse(url).hostname or "").lower()
    res: dict[str, Any] = {
        "url": url,
        "host": host,
        "status": "BLOCKED",
        "http": None,
        "overlap": 0.0,
        "checked_at": None,
    }
    if not url.startswith("http"):
        res["status"] = "DEAD"
        res["note"] = "非 http(s) 链接"
        return res

    txt = f.get(url, as_text=True)
    # Fetcher 已把结果写入自身 log，这里从 log 尾部读最后一次状态
    last = f.log.entries[-1] if f.log.entries else {}
    res["http"] = last.get("http")
    res["checked_at"] = last.get("url") and None

    if txt is None:
        code = last.get("http")
        if code in (404, 410):
            res["status"] = "DEAD"
        else:
            res["status"] = "BLOCKED"
        res["note"] = last.get("note", "")[:200]
        return res

    page_tokens = _tokens(txt[:120_000])
    title_tokens = _tokens(item.get("title", ""))
    if title_tokens:
        overlap = len(page_tokens & title_tokens) / len(title_tokens)
    else:
        overlap = 0.0
    res["overlap"] = round(overlap, 3)
    if overlap >= 0.6:
        res["status"] = "VERIFIED"
    elif overlap >= 0.25:
        res["status"] = "REACHABLE"
    else:
        res["status"] = "REACHABLE"
        res["note"] = "词重合偏低，可能标题被改写或页面为 JS 渲染"
    return res


def verify_batch(
    f: Fetcher, items: list[dict[str, Any]], max_items: int = 20
) -> dict[str, Any]:
    results = []
    for it in items[:max_items]:
        r = verify_one(f, it)
        r["title"] = it.get("title", "")[:120]
        r["id"] = it.get("id", "")
        results.append(r)
    summary: dict[str, int] = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    return {"summary": summary, "results": results, "checked": len(results)}
