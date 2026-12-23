"""Public feed adapters. Keep short, attributed excerpts; do not infer publication dates."""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlsplit

import feedparser

import activity
from catalog import ORIGINAL_FEEDS, RAW, Source, lead_source
from webread import Reader, ReadError, article_url

AI = re.compile(
    r"\b(ai|llms?|ml|agents?|agentic|moe|vision.language|reinforcement learning|llm[s]?|vla|asr|text.to.speech|speech recognition|diffusion|generative ai|gpt\w*|agentic|chatgpt|claude|deepseek|gemini|llama|copilot|openai|nvidia|"
    r"mistral|hugging face|robotics|transformers?|machine learning|deep learning|inference|generative|"
    r"computer vision|neural networks?|text.to.image|codex|cuda|gpu[s]?|language models?|anthropic)\b|"
    r"AI(?:应用|编程|助手|模型|技术|芯片|产业|公司|产品|工具|创业|智能|算力|搜索|硬件|平台|训练|代理|推理|大模型)|"
    r"[\u4e00-\u9fff]AI(?![A-Z])|人工智能|生图|大模型|多模态|机器学习|深度学习|生成式|图像生成|智能体|机器人|具身智能|算力|英伟达|智谱|通义千问|文心一言|豆包",
    re.I,
)
PAPER_ID = re.compile(r"(?<!\d)(\d{4}\.\d{4,5})(?:v\d+)?(?!\d)")
RELEASE_LIMIT = 8
MAX_SUMMARY = 350


@dataclass
class Entry:
    title: str
    url: str
    published: str | None
    summary: str
    heat: int | None = None
    meta: dict = field(default_factory=dict)


def clean(value, limit=MAX_SUMMARY):
    text = html.unescape(str(value or "")[:20_000])
    text = re.sub(r"(?<!!)\[([^\]\n]{1,400})\]\(https?://[^)]*\)", r"\1", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", text)
    # A less-than sign in an upper bound (e.g. ">=0.8,<0.9") is not the start
    # of a tag. Do not drop the rest of a sentence up to the next ">".
    text = re.sub(
        r"(?is)<!--.*?-->|<(script|style)\b[^>]*>.*?(?:</\1\s*>|$)|!\[[^\]]*\]\([^)]*\)"
        r"|</?[a-z][\w:.-]*(?:\s[^<>]*)?/?>|https?://\S+",
        " ",
        text,
    )
    return re.sub(r"\s+", " ", re.sub(r"[#*\[\]`]|\(\)", "", text)).strip(" -")[:limit]


def date_of(value):
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%Y.%m.%d", "%Y年%m月%d日"):
        try:
            return datetime.strptime(value.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def feed_time(value):
    if not value:
        return None
    try:
        return datetime(*value[:6], tzinfo=timezone.utc).isoformat(timespec="seconds")
    except (ValueError, OverflowError, TypeError):
        return None


def citations(raw, base, exclude):
    links = []
    for link in re.findall(r"""(?i)href\s*=\s*["']([^"']+)["']""", raw[:40_000]):
        try:
            url = article_url(html.unescape(link), base)
        except ValueError:
            continue
        if url != exclude and url not in links and not re.search(r"(?i)\.(png|jpe?g|gif|svg|webp)$", url):
            links.append(url)
        if len(links) == 5:
            break
    return links


def syndic(s: Source, doc):
    parsed = feedparser.parse(doc.content, resolve_relative_uris=False)
    if not parsed.entries and parsed.bozo:
        raise ReadError("parse", "无法解析订阅内容，请检查 RSS/Atom 格式")
    limit = {"pypi": 4, "digest": 12, "atom": 6}.get(s.kind, 30)
    for v in parsed.entries[:limit]:
        try:
            url = article_url(v.get("link", ""), doc.url) if v.get("link") else None
        except ValueError:
            continue
        if not url:
            continue
        title = clean(v.get("title"))
        source_text = v.get("summary") or (v.get("content") or [{}])[0].get("value") or title
        summary = clean(source_text) if source_text not in ("None", "null") else ""
        published = feed_time(v.get("published_parsed"))
        meta = {}
        if not published:
            if updated := feed_time(v.get("updated_parsed")):
                meta.update(time_hint=updated, time_label="条目更新时间")
        if s.kind in ("atom", "github"):
            release = urlsplit(url)
            prefix = "/" + s.project + "/releases/tag/"
            if release.hostname != "github.com" or not release.path.casefold().startswith(prefix.casefold()):
                continue
            tag = unquote(release.path[len(prefix) :])
            if not tag or tag.startswith("viable/"):
                continue
            meta.update(version=tag)
            title = f"{s.name} 发布 {tag}"
        elif s.kind == "pypi":
            if urlsplit(url).hostname != "pypi.org" or not title:
                continue
            meta.update(version=title)
            title = f"{s.name} 发布 {title}"
        elif s.kind == "digest":
            # Two languages of one report are the same event, not corroboration.
            match = re.fullmatch(r"(\d{4}-\d\d-\d\d)/([a-z-]+)", urlsplit(url).fragment)
            if match:
                meta["series_id"] = "radar:" + match[1] + "/" + match[2].removesuffix("-en")
        elif s.name == "arXiv · AI":
            pid = PAPER_ID.search(url)
            if pid:
                meta["paper_id"] = pid[1]
        if s.ai_only and not AI.search(title + " " + summary):
            continue
        if not title:
            continue
        if s.kind not in ("atom", "github", "pypi"):
            meta["citations"] = citations(source_text, url, url)
        yield Entry(title, url, published, summary or title, meta=meta)


def github(s, doc):
    data = json.loads(doc.content)
    if not isinstance(data, list):
        raise ReadError("parse", "GitHub 未返回发布记录")
    limit = 6 if s.url.endswith("per_page=6") else 10
    for v in data[:limit]:
        if v.get("draft") or not v.get("published_at") or not v.get("tag_name"):
            continue
        url = article_url(v.get("html_url", ""))
        u = urlsplit(url)
        if u.hostname != "github.com" or not u.path.casefold().startswith(
            f"/{s.project}/releases/tag/".casefold()
        ):
            continue
        tag = v["tag_name"]
        total, parts = activity.reactions(v.get("reactions"))
        yield Entry(
            f"{s.name} 发布 {tag}",
            url,
            v["published_at"],
            clean(v.get("body") or v.get("name")),
            total,
            dict(
                version=tag,
                prerelease=bool(v.get("prerelease")),
                metric=activity.METRICS["github"],
                release_id=v.get("id") if type(v.get("id")) is int else None,
                reactions=parts,
            ),
        )


def npm(s, doc):
    data = json.loads(doc.content)
    if data.get("name") != s.project:
        raise ReadError("parse", "包名与订阅不符")
    versions = data.get("versions", {})
    dates = data.get("time", {})
    for version in sorted((v for v in dates if v in versions), key=dates.get, reverse=True)[:RELEASE_LIMIT]:
        info = versions[version]
        yield Entry(
            f"{s.name} 发布 {version}",
            f"https://www.npmjs.com/package/{s.project}/v/{quote(version)}",
            dates[version],
            clean(info.get("description")),
            meta={"version": version},
        )


def crates(s, doc):
    data = json.loads(doc.content)
    if data["crate"]["id"] != s.project:
        raise ReadError("parse", "crate 与订阅不符")
    for info in data["versions"][:RELEASE_LIMIT]:
        if not info.get("yanked"):
            version = info["num"]
            yield Entry(
                f"{s.name} 发布 {version}",
                f"https://crates.io/crates/{s.project}/{quote(version)}",
                info["created_at"],
                clean(data["crate"]["description"]),
                meta={"version": version},
            )


def hacker_news(doc):
    for v in json.loads(doc.content)["hits"]:
        if not v.get("title") or not str(v.get("objectID", "")).isdigit():
            continue
        thread = "https://news.ycombinator.com/item?id=" + str(v["objectID"])
        yield Entry(
            clean(v["title"]),
            v.get("url") or thread,
            v["created_at"],
            clean(v.get("story_text") or v["title"]),
            v.get("points"),
            {"metric": activity.METRICS["hn"], "via": thread, "comments": v.get("num_comments")},
        )


class Links(HTMLParser):
    """Only news-index anchors and explicit dates; no JavaScript or page body storage."""

    def __init__(self, base, pattern):
        super().__init__()
        self.base, self.pattern = base, pattern
        self.current = None
        self.links = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self.current = None
            dest = a.get("href")
            if dest:
                try:
                    url = article_url(dest, self.base)
                except ValueError:
                    return
                if urlsplit(url).hostname == urlsplit(self.base).hostname and self.pattern.fullmatch(
                    urlsplit(url).path
                ):
                    self.current = {"url": url, "parts": [], "label": a.get("aria-label"), "date": None}
        if self.current and tag == "time" and a.get("datetime"):
            self.current["date"] = a["datetime"]

    def handle_data(self, data):
        if self.current and data.strip():
            self.current["parts"].append(data.strip())

    def handle_endtag(self, tag):
        if tag == "a" and self.current:
            self.links.append(self.current)
            self.current = None


def news_page(s, doc):
    pattern = re.compile(r"/news/[\w-]+") if s.name == "Anthropic News" else re.compile(r"/articles/[\w-]+")
    parser = Links(doc.url, pattern)
    parser.feed(doc.content.decode("utf-8", errors="replace"))
    used = set()
    for link in parser.links:
        parts = link["parts"]
        date_text = next((p for p in parts if date_of(p)), None)
        stamp = link["date"] or (date_of(date_text) if date_text else None)
        pieces = [
            p
            for p in parts
            if p != date_text and p not in ("Announcements", "Product", "Research", "Policy", "Read more")
        ]
        title = clean(link["label"] or (pieces[0] if pieces else ""))
        if link["url"] in used or len(title) < 6:
            continue
        used.add(link["url"])
        yield Entry(title, link["url"], stamp, clean(" ".join(pieces[1:])) or title)
        if len(used) >= 25:
            break


def index_records(content):
    # The two publishers' lists use scalar, single-line front matter. Ignore nested
    # tags and unknown fields rather than interpreting arbitrary YAML directives.
    for block in re.split(r"(?m)^- (?=title:|local:)", content.decode(errors="replace"))[1:]:
        record = {}
        for key, value in re.findall(
            r"(?m)^(?:  )?(title|path|description|date|slug|local):[ \t]*(.+)$", block
        ):
            record[key] = value.strip().strip("\"'")
        yield record


def cookbook(doc):
    project = "anthropics/anthropic-cookbook" if "/anthropics/" in doc.url else "openai/openai-cookbook"
    base = "https://github.com/" + project + "/blob/main/"
    items = sorted(index_records(doc.content), key=lambda x: x.get("date", ""), reverse=True)
    for record in items[:15]:
        path = record.get("path", "")
        if not path or not path.endswith((".md", ".ipynb", ".py")) or ".." in path or not record.get("title"):
            continue
        url = base + quote(path)
        yield Entry(
            clean(record["title"]),
            url,
            date_of(record.get("date")),
            clean(record.get("description")),
            meta={
                "time_label": "教程日期",
                "via": base + "registry.yaml",
            },
        )


def hf_posts(doc, reader):
    """Official blog repository fallback, only read small text metadata and short excerpts."""
    records = list(index_records(doc.content))
    for record in reversed(records[-5:]):
        slug = record.get("local", "")
        if not re.fullmatch(r"[\w-]+", slug):
            continue
        loc = RAW + "huggingface/blog/main/" + slug + ".md"
        try:
            raw = reader.get(loc, limit=900_000).content.decode(errors="replace")
        except ReadError as e:
            if e.code in ("proxy_denied", "rate_limit", "blocked"):
                raise
            continue
        title = re.search(r"(?m)^title:\s*(.+)", raw[:3000]) or re.search(r"(?m)^# (.+)", raw)
        if not title:
            continue
        excerpt = next(
            (
                p.strip()
                for p in raw.split("\n\n")
                if len(p) > 85 and p.strip()[:1].isalpha() and "title:" not in p
            ),
            "",
        )
        yield Entry(
            clean(title[1].strip().strip("\"'")),
            "https://huggingface.co/blog/" + slug,
            date_of(record.get("date")),
            clean(excerpt),
            meta={"via": "https://github.com/huggingface/blog/blob/main/" + slug + ".md"},
        )


def dair(doc, reader):
    years = re.findall(r"\(years/(20\d\d)\.md#", doc.content.decode(errors="replace"))
    if not years:
        return
    yr = max(years)
    index = reader.get(RAW + f"dair-ai/ML-Papers-of-the-Week/main/years/{yr}.md").content.decode(
        errors="replace"
    )
    section = ""
    count = 0
    for line in index.splitlines():
        if line.startswith("## "):
            section = clean(line)
        if not line.startswith("|"):
            continue
        m = re.search(r"\*\*([^*]+)\*\*\s*[-–:]\s*(.*?)\s*\|.*?\[Paper\]\((https://[^)]+)", line)
        if not m:
            continue
        title, excerpt, ref = m.groups()
        pid = PAPER_ID.search(ref)
        meta = {
            "via": f"https://github.com/dair-ai/ML-Papers-of-the-Week/blob/main/years/{yr}.md",
            "period": section,
        }
        if pid:
            meta.update(paper_id=pid[1], citations=["https://arxiv.org/abs/" + pid[1]])
        yield Entry(clean(title), ref, None, clean(excerpt.split("<br>")[0]), meta=meta)
        count += 1
        if count >= 18:
            break


def cv_papers(doc):
    records = re.findall(
        r"\|\*\*(\d{4}-\d\d-\d\d)\*\*\|\*\*(.+?)\*\*\|([^|]*)\|.*?arxiv\.org/abs/(\d{4}\.\d{4,5})",
        doc.content.decode(errors="replace"),
    )
    used = set()
    for stamp, title, authors, pid in sorted(records, reverse=True):
        if pid in used:
            continue
        used.add(pid)
        yield Entry(
            clean(title),
            "https://arxiv.org/abs/" + pid,
            None,
            clean(authors),
            meta={
                "paper_id": pid,
                "time_hint": date_of(stamp),
                "time_label": "索引标注日期",
                "via": "https://github.com/Vincentqyw/cv-arxiv-daily",
            },
        )
        if len(used) >= 15:
            break


def paper_index(doc):
    for p in json.loads(doc.content)[:25]:
        info = p.get("details") or {}
        link = info.get("arxiv_page_url") or p.get("paper_url", "")
        pid = PAPER_ID.search(link)
        if not pid:
            continue
        yield Entry(
            clean(p["title"]),
            "https://arxiv.org/abs/" + pid[1],
            None,
            clean(info.get("abstract") or p["title"]),
            meta={
                "via": "https://github.com/AtharvaDomale/Daily-HuggingFace-AI-Papers",
                "paper_id": pid[1],
                "time_hint": date_of(p.get("scraped_date")),
                "time_label": "目录收录日",
                "citations": ["https://huggingface.co/papers/" + pid[1]],
            },
        )


def robotics(doc, reader):
    pattern = r"\(issues/issue-(\d+)\.md\)\s*\|\s*(\d{4}-\d\d-\d\d)\s*\|"
    for issue, stamp in re.findall(pattern, doc.content.decode(errors="replace"))[:2]:
        path = f"kingdream-cn/embodied-ai-weekly/main/issues/issue-{issue}.md"
        body = reader.get(RAW + path).content.decode(errors="replace")
        via = "https://github.com/kingdream-cn/embodied-ai-weekly/blob/main/issues/issue-" + issue + ".md"
        for block in re.split(r"(?m)^### ", body)[1:18]:
            link = re.match(r"\d+\.\s+\[(.+?)\]\((https://[^)]+)\)", block)
            if not link:
                continue
            blurb = re.search(r"(?m)^- \*\*核心亮点[：:]\*\*(.+)", block)
            excerpt = clean(blurb[1]) if blurb else clean(link[1])
            meta = {"via": via, "time_hint": date_of(stamp), "time_label": "周刊发布日期"}
            if pid := re.search(
                r"(?:arxiv[:： ]+|arxiv.org/(?:abs|pdf)/)(\d{4}\.\d{4,5})", link[2] + " " + excerpt, re.I
            ):
                meta.update(paper_id=pid[1], citations=["https://arxiv.org/abs/" + pid[1]])
            yield Entry(clean(link[1]), link[2], None, excerpt, meta=meta)


def weekly(doc, reader):
    for issue in re.findall(r"\(docs/issue-(\d+)\.md\)", doc.content.decode(errors="replace"))[:3]:
        path = f"ruanyf/weekly/master/docs/issue-{issue}.md"
        content = reader.get(RAW + path).content.decode(errors="replace")
        title = clean(content.splitlines()[0])
        text = next(
            (p for p in content.split("\n\n") if AI.search(p) and len(p) > 30 and p[0] not in "#!|["), ""
        )
        if title and text and AI.search(title):
            yield Entry(
                title,
                f"https://github.com/ruanyf/weekly/blob/master/docs/issue-{issue}.md",
                None,
                clean(text),
            )


def news_index(doc):
    """This public third-party catalog is one lead source, including all of its outbound links."""
    owners = Counter()
    rows = json.loads(doc.content)
    selected = set()

    # Ensure small publishers also get room. Do not inherit the upstream ranking.
    def priority(row):
        name = lead_source({"listed_source": row.get("source")})
        return name not in ORIGINAL_FEEDS

    for r in sorted(rows[:1500], key=priority):
        title = clean(r.get("title"))
        summary = clean(r.get("summary"))
        publisher = clean(r.get("source"), 80)
        try:
            url = article_url(r.get("sourceUrl"))
        except ValueError:
            continue
        host = urlsplit(url).hostname
        if not title or not publisher or host in {"news.google.com", "t.co", "x.com", "twitter.com"}:
            continue
        if (
            url in selected
            or owners[publisher] >= 3
            or publisher in ("GitHub", "arXiv", "HuggingFace Papers")
        ):
            continue
        if not AI.search(title + " " + summary):
            continue
        owners[publisher] += 1
        selected.add(url)
        # Ignore the index's AI commentary, scores, AI selections and inferred engagement.
        meta = dict(
            listed_source=publisher,
            time_hint=r.get("publishedAt"),
            time_label="新闻索引标注时间",
            via="https://github.com/Jackychen-12/AI-Search/blob/main/data/items.json",
        )
        yield Entry(title, url, None, summary or title, meta=meta)
        if len(selected) >= 55:
            break


def projects(s, doc):
    count = 0
    for entry in json.loads(doc.content):
        if (
            entry["owner"]["login"].casefold() != s.project.casefold()
            or entry.get("private")
            or entry.get("fork")
            or entry.get("archived")
        ):
            continue
        name = entry.get("full_name", "")
        if not re.fullmatch(re.escape(s.project) + r"/[A-Za-z0-9._-]+", name, re.I):
            continue
        title = name
        summary = clean(entry.get("description"))
        if not summary:
            continue
        if s.ai_only and not AI.search(re.sub(r"[_-]", " ", name.split("/")[-1]) + " " + summary):
            continue
        meta = dict(time_hint=entry.get("created_at"), time_label="仓库创建时间", project=name)
        # Repository stars are available but denote lifetime attention, not heat for a new event.
        yield Entry(title, "https://github.com/" + name, None, summary, meta=meta)
        count += 1
        if count == 6:
            break


def daily_index(s, doc, reader):
    data = json.loads(doc.content)
    days = sorted(
        (day for day, val in data.get("days", {}).items() if val.get("count") and date_of(day)), reverse=True
    )
    seen = set()
    for day in days[:2]:
        path = s.project + "/main/papers/" + day[:4] + "/" + day + ".json"
        via = "https://github.com/" + s.project + "/blob/main/papers/" + day[:4] + "/" + day + ".json"
        try:
            papers = json.loads(reader.get(RAW + path).content)
        except ReadError as exc:
            if exc.code == "not_found":
                continue
            raise
        for rec in papers:
            pid = rec.get("arxivId") or rec.get("id", "").removeprefix("arxiv:")
            title = clean(rec.get("title"))
            if not title or pid in seen or not PAPER_ID.fullmatch(pid):
                continue
            seen.add(pid)
            meta = dict(
                paper_id=pid,
                via=via,
                time_hint=day,
                time_label="目录收录日",
                title_zh=clean(rec.get("titleZh")),
            )
            yield Entry(
                title,
                "https://arxiv.org/abs/" + pid,
                None,
                clean(rec.get("line") or rec.get("titleZh") or title),
                meta=meta,
            )
            if len(seen) == 12:
                return


def proceedings(doc, *, target=None, expected=None, sample_bytes=0):
    from xml.etree import ElementTree

    if b"\x00" in doc.content or re.search(rb"<!DOCTYPE|<!ENTITY", doc.content, re.I):
        raise ReadError("parse", "会议文件含不支持的 XML 声明")
    # A few explicitly registered proceedings exceed the normal document size. Consume
    # complete paper end events from the bounded prefix. Never complete a broken record.
    partial = bool(sample_bytes and len(doc.content) == sample_bytes)
    complete = set()
    tree = None
    try:
        parser = ElementTree.XMLPullParser(["start", "end"])
        parser.feed(doc.content)
        if not partial:
            parser.close()
        for event, node in parser.read_events():
            if tree is None and event == "start":
                tree = node
            elif event == "end" and node.tag == "paper":
                complete.add(node)
    except (ElementTree.ParseError, ValueError, LookupError) as err:
        raise ReadError("parse", "论文目录 XML 格式错误") from err
    if tree is None or not complete:
        raise ReadError("parse", "未读取到完整的论文记录")
    if tree.tag != "collection" or not re.fullmatch(r"\d{4}\.[a-z]+", tree.get("id", "")):
        raise ReadError("parse", "无法核对会议标识")
    if expected and tree.get("id") != expected:
        raise ReadError("parse", "论文库卷号与订阅不符")
    # Always retain the original AACL sample on updates, while allowing recent additions.
    total = 0
    volumes = tree.findall("volume")
    if target is None and volumes and volumes[0].get("type") == "journal":
        volumes.reverse()
    for volume in volumes:
        if not re.fullmatch(r"[\w-]+", volume.get("id", "")):
            continue
        papers = [el for el in volume.findall("paper") if el in complete]
        if target is None and not sample_bytes:
            if volume.get("type") == "journal":
                papers = papers[::-1]
            elif tree.get("id") == "2026.aacl":
                papers = papers[:15] + papers[15:][::-1]
            else:
                papers = papers[::-1]
        for paper in papers:
            if not paper.get("id", "").isdigit() or paper.find("title") is None:
                continue
            doc_id = f"{tree.get('id')}-{volume.get('id')}.{paper.get('id')}"
            if target and target != doc_id:
                continue
            doi = (paper.findtext("doi") or "").strip()
            title = clean("".join(paper.find("title").itertext()))
            abstract = (
                clean("".join(paper.find("abstract").itertext()))
                if paper.find("abstract") is not None
                else title
            )
            if not title:
                continue
            names = []
            for author in paper.findall("author")[:5]:
                full = clean(" ".join(author.findtext(f) or "" for f in ("first", "last")), 72)
                if full:
                    names.append(full)
            byline = "、".join(names)
            if len(paper.findall("author")) > 5 and names:
                byline += " 等"
            meta = dict(
                byline=byline,
                via="https://github.com/acl-org/acl-anthology/blob/master/data/xml/"
                + tree.get("id")
                + ".xml",
                time_hint=date_of(paper.get("ingest-date")) or date_of(volume.get("ingest-date")),
                time_label="论文库收录日期" if volume.get("type") == "journal" else "会议库收录日期",
            )
            if sample_bytes:
                meta.update(scope=f"目录开头 {sample_bytes // 1024} KiB 内的前 12 条完整论文记录")
            if re.fullmatch(r"10\.\d{4,9}/(?:[\w-][\w.-]*/){0,3}[\w-][\w.-]*", doi):
                meta.update(doi=doi, citations=["https://doi.org/" + doi])
            yield Entry(title, "https://aclanthology.org/" + doc_id, None, abstract, meta=meta)
            total += 1
            if target or total >= (20 if tree.get("id") == "2026.aacl" else 12):
                return


def radar_links(doc, reader):
    """Extract outbound public links without inheriting conclusions or synthesized scores."""
    days = json.loads(doc.content)["dates"]
    seen = set()
    for kind in ("ai-ph", "ai-web"):
        day = next((x["date"] for x in days if kind in x["reports"] and date_of(x["date"])), None)
        if not day:
            continue
        path = "duanyytop/agents-radar/master/digests/" + day + "/" + kind + ".md"
        via = "https://github.com/" + path.replace("/master/", "/blob/master/")
        content = reader.get(RAW + path, limit=350_000).content.decode(errors="replace")
        for block in content.splitlines():
            link = re.search(
                r"\[([^]]+)\]\((https://(?:www\.producthunt\.com/products/|www\.anthropic\.com/(?:news|research|engineering)/|openai\.com/index/)[^ )]+)\)",
                block,
            )
            if not link:
                continue
            title = clean(link[1])
            url = article_url(link[2])
            if url in seen:
                continue
            seen.add(url)
            owner = (
                "Product Hunt"
                if kind == "ai-ph"
                else "OpenAI"
                if urlsplit(url).hostname == "openai.com"
                else "Anthropic"
            )
            summary = clean(block.rstrip().strip("|").split("|")[-1]) if kind == "ai-ph" else title
            if kind == "ai-ph" and not AI.search(title + " " + summary):
                continue
            yield Entry(
                title,
                url,
                None,
                summary,
                meta=dict(via=via, listed_source=owner, time_hint=day, time_label="日报收录日期"),
            )


def parse(s: Source, doc, reader: Reader):
    if s.kind == "bulletin":
        from editions import bulletins

        return bulletins(s, doc, reader)
    if s.kind == "journal":
        from bulletins import journal

        return journal(s, doc, reader)
    if s.kind == "acl":
        return proceedings(doc, expected=s.project or "2026.aacl", sample_bytes=s.sample_bytes)
    if s.kind == "daily_index":
        return daily_index(s, doc, reader)
    if s.kind == "github" and urlsplit(doc.url).hostname == "api.github.com":
        return github(s, doc)
    if s.kind == "news" or (s.name == "机器之心" and doc.url.endswith(".com/")):
        return news_page(s, doc)
    if s.name == "Hugging Face" and doc.url.startswith(RAW):
        return hf_posts(doc, reader)
    single = {"npm": npm, "crates": crates, "org": projects}
    if s.kind in single:
        return single[s.kind](s, doc)
    simple = {
        "news_index": news_index,
        "cookbook": cookbook,
        "hn": hacker_news,
        "cv_papers": cv_papers,
        "hf_papers": paper_index,
    }
    if s.kind in simple:
        return simple[s.kind](doc)
    multi = {"radar_links": radar_links, "dair": dair, "robotics": robotics, "weekly": weekly}
    if s.kind in multi:
        return multi[s.kind](doc, reader)
    return syndic(s, doc)
