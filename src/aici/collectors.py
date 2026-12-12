"""多源情报采集器。

每个采集器只做一件事：拉取 → 归一化为统一 Item dict。
所有热度字段在无真实互动数据时一律为 None，并由调用方标记 unknown。
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from typing import Any

import feedparser

from .http import Fetcher
from .store import now_iso


def _clean(s: str, limit: int = 1200) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit]


def _item(**kw: Any) -> dict[str, Any]:
    base = {
        "id": "",
        "title": "",
        "url": "",
        "source": "",
        "source_type": "",
        "published_at": None,
        "collected_at": now_iso(),
        "summary": "",
        "metrics": {},
        "heat_evidence": None,
        "heat_captured_at": None,
        "credibility": "medium",
        "lang": "en",
    }
    base.update(kw)
    base["id"] = base["id"] or re.sub(r"\W+", "-", base["url"])[-80:]
    return base


# ---------------- Hacker News ----------------
def fetch_hn(f: Fetcher, limit: int = 30, query: str | None = None) -> list[dict[str, Any]]:
    """用 Algolia API 按时间倒序取 AI 相关故事（带回真实 points / comments）。"""
    params = {
        "tags": "story",
        "hitsPerPage": limit,
        "numericFilters": "points>10",
    }
    if query:
        params["query"] = query
    else:
        params["query"] = "AI"
    data = f.get("https://hn.algolia.com/api/v1/search_by_date", params=params)
    if not data:
        return []
    out = []
    for h in data.get("hits", []):
        title = h.get("title") or ""
        if not title:
            continue
        pts = h.get("points")
        cmt = h.get("num_comments")
        ts = h.get("created_at")
        out.append(
            _item(
                title=title,
                url=h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                source="Hacker News",
                source_type="community",
                published_at=ts,
                summary=_clean((h.get("story_text") or "")[:800] or title),
                metrics={"points": pts, "comments": cmt},
                heat_evidence=(
                    f"HN points={pts}, comments={cmt}（采集于 {now_iso()}）"
                    if pts is not None
                    else None
                ),
                heat_captured_at=now_iso() if pts is not None else None,
                credibility="high",
                id=f"hn-{h.get('objectID')}",
                discussion_url=f"https://news.ycombinator.com/item?id={h.get('objectID')}",
            )
        )
    return out


# ---------------- GitHub Trending（真实 star 增量需两次采样，这里取真实 star 总数） ----------------
def fetch_github(
    f: Fetcher, days_back: int = 7, per_page: int = 30, topic: str | None = None
) -> list[dict[str, Any]]:
    since = (datetime.now(timezone.utc).date()).isoformat()
    q = f"created:>{(datetime.now(timezone.utc).date()).isoformat()}"
    # 取最近 push 且 star 较高的 AI 仓库
    query = "topic:ai" if not topic else f"topic:{topic}"
    params = {
        "q": f"{query} pushed:>={since}",
        "sort": "stars",
        "order": "desc",
        "per_page": per_page,
    }
    data = f.get(
        "https://api.github.com/search/repositories",
        params=params,
        headers={"Accept": "application/vnd.github+json"},
    )
    if not data or "items" not in data:
        return []
    out = []
    for r in data["items"]:
        out.append(
            _item(
                title=f"{r['full_name']} — {r.get('description') or 'no description'}",
                url=r["html_url"],
                source="GitHub",
                source_type="repo",
                published_at=r.get("created_at"),
                summary=_clean(r.get("description") or "", 400),
                metrics={
                    "stars": r.get("stargazers_count"),
                    "forks": r.get("forks_count"),
                    "open_issues": r.get("open_issues_count"),
                    "language": r.get("language"),
                },
                heat_evidence=(
                    f"GitHub stars={r.get('stargazers_count')} forks={r.get('forks_count')}"
                    f"（采集于 {now_iso()}）"
                ),
                heat_captured_at=now_iso(),
                credibility="high",
                id=f"gh-{r['id']}",
            )
        )
    return out


# ---------------- Hugging Face ----------------
def fetch_hf(f: Fetcher, limit: int = 25) -> list[dict[str, Any]]:
    data = f.get(
        "https://huggingface.co/api/models",
        params={"sort": "lastModified", "direction": "-1", "limit": limit, "full": "false"},
    )
    if not isinstance(data, list):
        return []
    out = []
    for m in data:
        mid = m.get("modelId") or m.get("id") or ""
        if not mid:
            continue
        likes = m.get("likes")
        dl = m.get("downloads")
        out.append(
            _item(
                title=mid,
                url=f"https://huggingface.co/{mid}",
                source="Hugging Face",
                source_type="model",
                published_at=m.get("lastModified"),
                summary=f"pipeline={m.get('pipeline_tag')} tags={','.join((m.get('tags') or [])[:6])}",
                metrics={"likes": likes, "downloads": dl},
                heat_evidence=(
                    f"HF likes={likes}, downloads={dl}（采集于 {now_iso()}）"
                    if likes is not None
                    else None
                ),
                heat_captured_at=now_iso() if likes is not None else None,
                credibility="high",
                id=f"hf-{mid}",
            )
        )
    return out


# ---------------- arXiv ----------------
def fetch_arxiv(f: Fetcher, max_results: int = 25, query: str = "cat:cs.AI OR cat:cs.CL") -> list[dict[str, Any]]:
    url = "https://export.arxiv.org/api/query"
    params = {
        "search_query": query,
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    txt = f.get(url, params=params, as_text=True)
    if not txt:
        return []
    feed = feedparser.parse(txt)
    out = []
    for e in feed.entries:
        out.append(
            _item(
                title=_clean(e.get("title", ""), 300),
                url=e.get("link", ""),
                source="arXiv",
                source_type="paper",
                published_at=e.get("published"),
                summary=_clean(e.get("summary", ""), 900),
                metrics={},
                heat_evidence=None,
                credibility="high",
                id="ax-" + (e.get("id", "").split("/abs/")[-1] or ""),
            )
        )
    return out


# ---------------- 官方 RSS ----------------
OFFICIAL_FEEDS = {
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google DeepMind": "https://deepmind.google/blog/rss.xml",
    "Hugging Face Blog": "https://huggingface.co/blog/feed.xml",
    "Microsoft Research": "https://www.microsoft.com/en-us/research/feed/",
    "NVIDIA Blog": "https://blogs.nvidia.com/feed/",
    "Anthropic": "https://www.anthropic.com/news.rss",
    "Meta AI": "https://ai.meta.com/blog/rss/",
}


def fetch_official(f: Fetcher, per_feed: int = 6) -> tuple[list[dict[str, Any]], dict[str, str]]:
    out: list[dict[str, Any]] = []
    status: dict[str, str] = {}
    for name, url in OFFICIAL_FEEDS.items():
        txt = f.get(url, as_text=True)
        if not txt:
            status[name] = "BLOCKED"
            continue
        feed = feedparser.parse(txt)
        if not feed.entries:
            status[name] = "EMPTY"
            continue
        status[name] = "PASS"
        for e in feed.entries[:per_feed]:
            out.append(
                _item(
                    title=_clean(e.get("title", ""), 300),
                    url=e.get("link", ""),
                    source=name,
                    source_type="official",
                    published_at=e.get("published") or e.get("updated"),
                    summary=_clean(e.get("summary", ""), 800),
                    credibility="high",
                    id=f"of-{name[:4].lower()}-" + re.sub(r"\W+", "-", e.get("link", ""))[-60:],
                )
            )
    return out, status
