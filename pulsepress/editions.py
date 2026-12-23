"""Short dated notices in a publisher's Chinese and English project documents.

A bulletin is one observation with an optional matched counterpart. A translation
is useful for vocabulary and review but never counts as external corroboration.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from xml.etree import ElementTree

from catalog import BULLETINS, RAW
from channels import Entry, clean, date_of
from correlate import digest, release_key
from webread import ReadError

MAX_DOCUMENT = 420_000
# Optional matched square brackets are editorial date markers. Do not read
# Markdown links, partial months or arbitrary dates buried in content as notices.
STAMP = re.compile(
    r"^(?:[-*# ]+|<summary><strong>)\s*[*🔥· ]*(?P<bracket>\[)?"
    r"(?P<stamp>20\d\d[.-]\d{1,2}[.-]\d{1,2}|20\d\d年\d{1,2}月\d{1,2}日|[a-zA-Z]+ \d{1,2}, 20\d\d)"
    r"(?(bracket)\])(?!\()(?:\*+|[\s:：·-])+(?P<content>.*)"
)
TERM = re.compile(r"(?<![A-Za-z0-9])[a-zA-Z][a-zA-Z0-9]+(?:[._-][a-zA-Z0-9]+)*")
VERSION = re.compile(r"\d+(?:\.\d+)*")
GENERIC = {
    "api",
    "readme",
    "model",
    "github",
    "hugging",
    "face",
    "english",
    "chinese",
    "gpu",
    "cpu",
    "vram",
    "bf16",
    "fp16",
    "fp8",
    "nf4",
    "example",
    "code",
    "release",
    "day-0",
    "open",
    "source",
    "open-source",
    "support",
    "ai",
    "llm",
    "nvidia",
    "modelscope",
    "research",
    "tutorial",
    "editing",
    "mini",
    "training",
    "new",
    "updated",
    "official",
    "available",
    "avatar",
    "models",
    "python",
    "guide",
    "documentation",
    "examples",
    "welcome",
    "install",
}
MD_LINK = re.compile(r"\[([^\]\n]{1,300})\]\(([^)\n]{1,700})\)")


def pinned_revision(spec, doc):
    if (
        doc.url != spec.index
        or len(doc.content) > 500_000
        or b"<!DOCTYPE" in doc.content.upper()
        or b"<!ENTITY" in doc.content.upper()
    ):
        raise ReadError("parse", "更新目录不符合登记信息")
    try:
        root = ElementTree.fromstring(doc.content)
    except ElementTree.ParseError as exc:
        raise ReadError("parse", "更新目录格式有误") from exc
    target = root.find("{*}entry/{*}link")
    rev = (root.findtext("{*}entry/{*}id") or "").split("/")[-1]
    if (
        not any(link.get("href") == spec.index for link in root.findall("{*}link"))
        or target is None
        or not re.fullmatch("[0-9a-f]{40}", rev)
        or target.get("href") != f"https://github.com/{spec.repository}/commit/{rev}"
    ):
        raise ReadError("parse", "未能确认项目与文档的具体修订")
    return rev


def terms(s):
    return frozenset(
        t.lower()
        for t in TERM.findall(s)
        if len(t) >= 3
        and t.lower() not in GENERIC
        and (any(ch.isupper() for ch in t) or any(ch in "0123456789.-" for ch in t))
    )


@dataclass(frozen=True)
class Update:
    line: int
    day: str
    text: str
    terms: frozenset[str]
    versions: frozenset[str]
    paths: frozenset[str]

    def caption(self, limit=90):
        value = re.split(r"[。！；]|(?<=\w)\.(?=\s+[A-Z])", self.text, maxsplit=1)[0].strip()
        return value[:limit].rstrip() + "…" if len(value) > limit else value


def updates(raw):
    entries = []
    seen = set()
    for index, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        if not (match := STAMP.match(line[:3200])):
            continue
        day = date_of(match["stamp"])
        if not day or day > date.today().isoformat():
            continue
        body = match["content"]
        text = clean(MD_LINK.sub(r"\1", body)).strip("🔥· -:")
        if len(text) < 8 or (day, text) in seen:
            continue
        seen.add((day, text))
        # Compare references as strings only. Never retrieve a README's outbound links.
        paths = frozenset(
            re.sub("/(zh|en)/", "/", p)
            for _, p in MD_LINK.findall(body)
            if 16 <= len(p) <= 180 and p.startswith(("/docs/", "./docs/", "/examples/", "examples/"))
        )
        entries.append(Update(index, day, text, terms(text), frozenset(VERSION.findall(text)), paths))
        if len(entries) >= 80:
            break
    return sorted(entries, key=lambda x: x.day, reverse=True)


def anchors(left, right):
    if left.day != right.day:
        return []

    shared = sorted(left.terms & right.terms, key=lambda name: (-len(name), name))
    common_path = bool(left.paths & right.paths)
    if not common_path and not any(len(word) >= 5 or "-" in word for word in shared):
        return []
    return [*shared[:4]] + (["相同项目文档"] if common_path else [])


def differences(left, right):
    negated = re.compile(
        r"不再|尚未|取消|撤回|不支持|推迟|延期|否认|\b(?:discontinued|not|no longer|denied|postponed|removed|withdrawn)\b",
        re.I,
    )
    if bool(negated.search(left.text)) != bool(negated.search(right.text)):
        return "两版否定表达不同，需检查适用范围"
    if left.versions != right.versions:
        only_zh = sorted(left.versions - right.versions)
        only_en = sorted(right.versions - left.versions)
        zh = "中文多出 " + "、".join(only_zh[:5]) if only_zh else ""
        en = "英文多出 " + "、".join(only_en[:5]) if only_en else ""
        return "，".join(filter(None, (zh, en))) + "。请核对单位和上下文，详略不同也会出现这种情况"
    return ""


def paired(chinese, english):
    """Require unique one-to-one title cues in both directions, including on busy days."""
    by_zh = defaultdict(list)
    by_en = defaultdict(list)
    for left in chinese:
        for right in english:
            if keys := anchors(left, right):
                by_zh[left].append((right, keys))
                by_en[right].append(left)
    return {left: rows[0] for left, rows in by_zh.items() if len(rows) == 1 and len(by_en[rows[0][0]]) == 1}


def permalink(spec, revision, filename, line):
    return f"https://github.com/{spec.repository}/blob/{revision}/{filename}?plain=1#L{line}"


def release_notice(spec, chinese, english):
    """Use release identities only for a whole affirmative, matched version announcement."""
    if spec.repository != "infiniflow/ragflow":
        return None
    version = r"v?(\d+\.\d+\.\d+(?:-rc\d+)?)"
    zh = re.fullmatch(r"发布 RAGFlow " + version + r"。?", chinese.text)
    en = re.fullmatch(r"RAGFlow " + version + r" released\.?", english.text)
    if zh and en and zh[1] == en[1]:
        return release_key("RAGFlow", zh[1])
    return None


def extract(spec, rev, content, english):
    zh = updates(content)
    pairs = paired(zh, updates(english))
    for record in zh[:6]:
        title = record.caption(70).removeprefix("我们")
        if not title or not re.search(r"[\u4e00-\u9fff]", record.text):
            continue
        # The identity survives unrelated edits moving the exact same notice to another line.
        identity = f"notice:{spec.repository}:{record.day}:{digest(record.text)[:24]}"
        meta = dict(
            series_id=identity,
            time_hint=record.day,
            time_label="项目标注日期",
            via=f"https://github.com/{spec.repository}/commit/{rev}",
        )
        if record in pairs:
            original, keys = pairs[record]
            warning = differences(record, original)
            if not warning and (key := release_notice(spec, record, original)):
                meta["series_id"] = key
            meta["parallel_warning" if warning else "parallel"] = dict(
                warning=warning,
                title=original.caption(120),
                url=permalink(spec, rev, "README.md", original.line),
                anchors=keys,
                criteria="同一修订、日期和技术标记相符",
            )
        yield Entry(
            title, permalink(spec, rev, spec.chinese, record.line), None, record.text[:220], meta=meta
        )


def bulletins(source, doc, reader):
    spec = BULLETINS[source.name]
    rev = pinned_revision(spec, doc)
    base = f"{RAW}{spec.repository}/{rev}/"
    zh = reader.get(base + spec.chinese, limit=MAX_DOCUMENT).content
    try:
        en = reader.get(base + "README.md", limit=MAX_DOCUMENT).content
    except ReadError as exc:
        if exc.code not in ("not_found", "size"):
            raise
        en = b""
    return extract(spec, rev, zh, en)


def revision(ref):
    spec = BULLETINS.get(ref["name"])
    if not spec:
        return None
    base = f"https://github.com/{spec.repository}/blob/"
    match = re.fullmatch(
        re.escape(base) + r"([a-f0-9]{40})/" + re.escape(spec.chinese) + r"\?plain=1#L[1-9]\d{0,5}",
        ref["url"],
    )
    return match[1] if match else None


def check(ref, read):
    rev = revision(ref)
    if not rev:
        return "原始记录不属于登记项目或未锁定修订", False
    spec = BULLETINS[ref["name"]]
    base = f"{RAW}{spec.repository}/{rev}/"
    zh = read(base + spec.chinese, limit=MAX_DOCUMENT)
    en = (
        read(base + "README.md", limit=MAX_DOCUMENT)
        if ref.get("parallel") or ref.get("parallel_warning")
        else b""
    )
    item = next((x for x in extract(spec, rev, zh, en) if x.url == ref["url"]), None)
    if not item or (item.title, item.summary, item.meta["time_hint"]) != (
        ref["title"],
        ref["excerpt"],
        ref["time_hint"],
    ):
        return "修订内的行号、标题、摘要或日期不符", False
    if ref.get("parallel_warning"):
        if ref["parallel_warning"] != item.meta.get("parallel_warning"):
            return "中文条目可核，英文差异未复现", False
        return "已复查中文行与英文候选（同源），两版存在差别，请人工对照", False
    if ref.get("parallel") and ref["parallel"] != item.meta.get("parallel"):
        return "中文条目可核，英文版本对应关系待查", False
    suffix = "，中英文记录具有相同技术标记" if ref.get("parallel") else ""
    return f"已核对修订、行号与标注日期{suffix}（同源），发布方说法待核", True
