"""持久化：JSONL 情报库 + 去重索引 + 每日报告落盘。

设计要点（可审计）：
- 情报用 append-only JSONL，一行一条，可直接 diff / git 跟踪。
- 去重键 = sha1(规范化标题) 或 sha1(规范化URL)，跨天生效，写入 dedupe index。
- 所有写入必须先通过 config.assert_writable_target（禁止 C 盘 / 项目外）。
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import config

CST = timezone.utc  # 统一存 UTC，展示时转北京时间


def now_iso() -> str:
    return datetime.now(CST).replace(microsecond=0).isoformat()


def bj_time(iso: str | None = None) -> str:
    """UTC ISO -> 北京时间字符串。"""
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    bj = dt.astimezone(timezone.utc).replace(tzinfo=None)
    # 北京时间 = UTC+8，手工加，避免依赖 tzdata
    from datetime import timedelta

    bj = bj + timedelta(hours=8)
    return bj.strftime("%Y-%m-%d %H:%M")


def norm_title(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "").lower()
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", t)
    return t.strip()


def norm_url(u: str) -> str:
    u = (u or "").strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    u = u.split("#")[0]
    u = re.sub(r"[?&](utm_[^&=]+|ref|source)=[^&]*", "", u)
    return u.rstrip("/")


def fingerprint(item: dict[str, Any]) -> str:
    base = norm_url(item.get("url", "")) or norm_title(item.get("title", ""))
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def title_fp(title: str) -> str:
    return hashlib.sha1(norm_title(title).encode("utf-8")).hexdigest()[:16]


class Store:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or config.project_root()
        self.research_dir = self.root / "research"
        self.research_dir.mkdir(parents=True, exist_ok=True)
        self.items_path = self.research_dir / "items.jsonl"
        self.dedupe_path = self.research_dir / "dedupe_index.json"

    # ---------- 情报 ----------
    def existing_fps(self) -> tuple[set[str], set[str]]:
        urls: set[str] = set()
        titles: set[str] = set()
        if self.dedupe_path.exists():
            try:
                d = json.loads(self.dedupe_path.read_text(encoding="utf-8"))
                urls = set(d.get("url_fp", []))
                titles = set(d.get("title_fp", []))
            except Exception:  # noqa: BLE001
                pass
        return urls, titles

    def load_items(self) -> list[dict[str, Any]]:
        if not self.items_path.exists():
            return []
        out = []
        for line in self.items_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def append_items(self, items: Iterable[dict[str, Any]]) -> int:
        config.assert_writable_target(self.items_path)
        urls, titles = self.existing_fps()
        added = 0
        with self.items_path.open("a", encoding="utf-8", newline="\n") as f:
            for it in items:
                ufp = fingerprint(it)
                tfp = title_fp(it.get("title", ""))
                if ufp in urls or (tfp in titles and norm_title(it.get("title", ""))):
                    it["_dup"] = True
                    continue
                urls.add(ufp)
                titles.add(tfp)
                it["_fp"] = ufp
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
                added += 1
        self.dedupe_path.write_text(
            json.dumps(
                {"url_fp": sorted(urls), "title_fp": sorted(titles), "updated": now_iso()},
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return added

    # ---------- 通用 JSON ----------
    def save_json(self, rel: str, obj: Any) -> Path:
        path = config.assert_writable_target(self.root / rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def save_text(self, rel: str, text: str) -> Path:
        path = config.assert_writable_target(self.root / rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path
