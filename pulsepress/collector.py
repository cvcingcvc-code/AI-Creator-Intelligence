import hashlib
import html
import ipaddress
import os
import re
import socket
import ssl
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
import httpx

import db as d

PROJECTS = {
    "Ollama": "ollama/ollama",
    "Claude Code": "anthropics/claude-code",
    "OpenAI Codex": "openai/codex",
    "vLLM": "vllm-project/vllm",
    "Transformers": "huggingface/transformers",
    "Gemini CLI": "google-gemini/gemini-cli",
    "OpenAI Python": "openai/openai-python",
    "LangChain": "langchain-ai/langchain",
    "AutoGen": "microsoft/autogen",
    "Dify": "langgenius/dify",
}
FEEDS = {
    "OpenAI": "openai.com/news/rss.xml",
    "DeepMind": "deepmind.google/blog/rss.xml",
    "Google AI": "blog.google/technology/ai/rss/",
    "Microsoft AI": "blogs.microsoft.com/ai/feed/",
    "NVIDIA": "blogs.nvidia.com/feed/",
    "Hugging Face": "huggingface.co/blog/feed.xml",
    "arXiv · AI": "rss.arxiv.org/rss/cs.AI",
    "Product Hunt": "www.producthunt.com/feed",
    "IT之家": "www.ithome.com/rss/",
    "机器之心": "www.jiqizhixin.com/rss",
    "量子位": "www.qbitai.com/feed",
}
CATEGORIES = {
    "大语言模型": "llm gpt gemini claude llama transformers model 模型",
    "AI Agent": "agent mcp tool-use claude-code codex 智能体",
    "AI 编程": "codex claude\u00a0code python gemini\u00a0cli code 编程",
    "AI 搜索与 GEO": "search retrieval rag 搜索",
    "AI 自动化": "workflow automation dify langchain 自动化",
    "人工智能基础知识": "training reasoning attention tokenizer 推理",
    "开源项目": "github 开源 ollama",
    "GPU 与算力": "cuda gpu vllm nvidia 算力",
    "机器人与具身智能": "robot robotics 具身 机器人",
    "AI 硬件": "chip hardware 芯片 硬件",
    "AI 医疗": "medical health 医疗",
    "AI 教育": "education tutor 教育",
    "AI 金融": "finance bank 金融",
    "AI 工业制造": "manufacturing 工业 制造",
    "AI 文旅": "tourism travel 文旅",
    "AI 电商": "ecommerce shopping 电商",
    "AI 办公": "office copilot 办公",
    "AI 创业与商业化": "startup funding 融资",
    "AI 安全与隐私": "privacy security 安全 隐私",
    "AI 政策与行业变化": "policy regulation 政策 监管",
}
AI = re.compile(
    r"\b(ai|llm\w*|gpt\w*|agentic|chatgpt|claude|deepseek|gemini|machine learning|copilot|openai|nvidia)\b|人工智能|模型|智能体|机器人|算力|生成式",
    re.I,
)
TLS = ssl.create_default_context()


def seed(c):
    sources = [
        (k, f"https://api.github.com/repos/{v}/releases?per_page=10", "github", 14)
        for k, v in PROJECTS.items()
    ]
    sources += [
        (k, "https://" + v, "rss", 9 if k in ("Product Hunt", "IT之家", "机器之心", "量子位") else 13)
        for k, v in FEEDS.items()
    ]
    sources += [
        ("Hacker News", "https://hn.algolia.com/api/v1/search?query=LLM&tags=story", "hn", 8),
        ("Anthropic News", "https://www.anthropic.com/news", "news", 14),
    ]
    for name, url, kind, trust in sources:
        if not d.one(c, d.sources, url=url):
            d.add(
                c,
                d.sources,
                name=name,
                url=url,
                kind=kind,
                trust=trust,
                enabled=True,
                status="未检测",
                count=0,
            )
    search = "https://api.search.brave.com/res/v1/web/search"
    if not d.one(c, d.sources, url=search):
        d.add(
            c,
            d.sources,
            name="Brave Search",
            url=search,
            kind="search",
            trust=7,
            enabled=False,
            status="未配置",
            count=0,
        )
    for name, terms in CATEGORIES.items():
        if not d.one(c, d.industries, name=name):
            d.add(c, d.industries, name=name, terms=terms.replace("\u00a0", "~").split(" "))


def public_url(url, resolve=False):
    u = urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.port not in (443, None)
        or "\\" in url
    ):
        raise ValueError("仅允许公开 HTTPS 链接")
    if resolve:
        addresses = socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError("禁止内网地址")
    return urlunsplit(
        (
            u.scheme,
            u.netloc.lower(),
            u.path.rstrip("/"),
            urlencode(
                [(k, v) for k, v in parse_qsl(u.query) if not k.startswith(("utm_", "fbclid", "gclid"))]
            ),
            "",
        )
    )


def clean(text):
    text = re.sub(r"!\[.*?\]\(.*?\)|<[^>]*>|https?://\S+", " ", html.unescape(text or ""))
    return re.sub(r"\s+", " ", re.sub(r"[#*\[\]`]|\(\)", "", text)).strip(" -")[:350]


def get_bytes(url, custom=False):
    public_url(url, custom)
    with httpx.stream(
        "GET", url, verify=TLS, timeout=10, headers={"User-Agent": "PulsePress/1.0 RSS reader"}
    ) as r:
        r.raise_for_status()
        content = bytearray()
        for chunk in r.iter_bytes():
            content.extend(chunk)
            if len(content) > 4_000_000:
                raise ValueError("响应超过 4 MB")
        return bytes(content)


def web_search(url):
    key = os.getenv("SEARCH_API_KEY")
    cap = int(os.getenv("SEARCH_DAILY_LIMIT") or 0)
    if os.getenv("PULSE_ENABLE_PAID") != "1" or not key or cap <= 0:
        raise ValueError("需显式启用搜索和限额")
    with d.engine.begin() as c:
        cfg = d.config(c)
        name = "search_daily"
        stored = d.one(c, d.settings, name=name)
        value = stored["value"] if stored else {}
        day = d.now()[:10]
        count = value.get(day, 0)
        if count >= cap:
            raise ValueError("搜索已达日限额")
        words = [k["word"] for k in d.rows(c, d.keywords) if k["kind"] != "黑名单"]
        d.put(c, d.settings, dict(name=name), value={day: count + 1})
    query = "AI " + (" OR ".join(words[:8]) if words else "artificial intelligence")
    params = {"q": query[:300], "freshness": "pw", "count": 15}
    if cfg["language"] != "全部":
        params["search_lang"] = "zh-hans" if cfg["language"] == "中文" else "en"
    result = httpx.get(url, params=params, headers={"X-Subscription-Token": key}, verify=TLS, timeout=12)
    result.raise_for_status()
    for row in result.json().get("web", {}).get("results", []):
        yield clean(row["title"]), row["url"], None, clean(row.get("description")), None


def parse(source):
    import json

    name, kind = source["name"], source["kind"]
    if kind == "search":
        yield from web_search(source["url"])
        return
    data = get_bytes(source["url"], kind == "custom")
    if kind == "github":
        for v in json.loads(data):
            if v.get("draft") or not v.get("published_at"):
                continue
            title = f"{name} 发布 {v['tag_name']}"
            yield (
                title,
                v["html_url"],
                v["published_at"],
                clean(v.get("body") or v.get("name")),
                v.get("reactions", {}).get("total_count"),
            )
    elif kind == "hn":
        for v in json.loads(data)["hits"]:
            yield (
                v["title"],
                v.get("url") or "https://news.ycombinator.com/item?id=" + v["objectID"],
                v["created_at"],
                clean(v.get("story_text") or v["title"]),
                v.get("points"),
            )
    elif kind == "news":
        for slug, title in re.findall(r'<a[^>]+href="(/news/[^"]+)"[^>]*>(.*?)</a>', data.decode(), re.S):
            title = clean(title)
            if len(title) > 12:
                yield title, "https://www.anthropic.com" + slug, None, title, None
    else:
        for v in feedparser.parse(data).entries[:45]:
            t = v.get("published_parsed")
            title = clean(v.get("title"))
            yield (
                title,
                v.get("link"),
                datetime(*t[:6], tzinfo=timezone.utc).isoformat() if t else None,
                clean(v.get("summary") or title),
                None,
            )


def fetch(source):
    try:
        results = list(parse(source))
        return results, None if results else "没有可识别的条目"
    except ValueError as e:
        return [], str(e) if source["kind"] == "search" and str(e) in (
            "搜索已达日限额",
            "需显式启用搜索和限额",
        ) else "无效来源或格式"
    except httpx.HTTPStatusError as e:
        return [], f"HTTP {e.response.status_code}"
    except Exception as e:
        return [], type(e).__name__ + (" · 访问被拒绝 (403)" if "403" in str(e) else " · 请检查网络或格式")


def digest(s):
    return hashlib.sha256(s.casefold().encode()).hexdigest()


def classify(text, industries):
    text = text.lower()
    matches = {
        i["name"]: [w.replace("~", " ") for w in i["terms"] if w.lower().replace("~", " ") in text]
        for i in industries
    }
    labels = sorted((k for k, v in matches.items() if v), key=lambda k: -len(matches[k]))
    return labels or ["人工智能基础知识"], list(dict.fromkeys(w for v in matches.values() for w in v))[:12]


def collect():
    with d.engine.connect() as c:
        enabled = d.rows(c, d.sources, d.sources.c.enabled.is_(True))
        industries = d.rows(c, d.industries)
        blocked = [k["word"].lower() for k in d.rows(c, d.keywords) if k["kind"] == "黑名单"]
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(fetch, enabled))
    added = duplicate = ok = 0
    with d.engine.begin() as c:
        recent = d.rows(c, d.events, order=d.events.c.id.desc(), limit=500)
        for src, (values, error) in zip(enabled, results, strict=True):
            accepted = 0
            for title, url, pub, summary, heat in values:
                if not title or not url:
                    continue
                text = title + " " + summary
                if any(w in text.lower() for w in blocked) or (
                    src["name"] in ("IT之家", "Product Hunt") and not AI.search(text)
                ):
                    continue
                try:
                    url = public_url(url)
                    pub = (
                        datetime.fromisoformat(pub.replace("Z", "+00:00"))
                        .astimezone(d.TZ)
                        .isoformat(timespec="seconds")
                        if pub
                        else None
                    )
                except (ValueError, TypeError):
                    continue
                accepted += 1
                key = re.sub(r"[^\w.]+", "", title.casefold())
                if not key:
                    continue
                title_key = digest(key)
                # Version identifiers disambiguate repeated generic patch messages.
                fingerprint = digest(
                    (title if src["kind"] == "github" or len(summary) < 55 else "") + summary
                )
                raw = d.raw.c
                found = d.rows(
                    c,
                    d.raw,
                    (raw.url == url) | (raw.title_key == title_key) | (raw.fingerprint == fingerprint),
                    limit=1,
                )
                if found:
                    old = found[0]
                    if old["url"] == url and old["source"] == src["id"] and heat is not None:
                        d.edit(c, d.raw, old["id"], heat=heat)
                    if old["url"] == url or old["source"] == src["id"] or d.one(c, d.raw, url=url):
                        duplicate += 1
                        continue
                    event_id = old["event"]
                    # Retain an independent citation for the same story.
                    title_key = digest(key + url)
                    fingerprint = digest(fingerprint + url)
                else:
                    event_id = None
                tags, terms = classify(text + (" github" if src["kind"] == "github" else ""), industries)
                if not event_id and src["kind"] != "github":
                    match = next(
                        (
                            v
                            for v in recent
                            if len(key) > 12
                            and SequenceMatcher(None, key, v["signature"]).ratio() >= 0.90
                            and re.findall(r"\d+", key) == re.findall(r"\d+", v["signature"])
                        ),
                        None,
                    )
                    event_id = match and match["id"]
                if not event_id:
                    parent = next(
                        (
                            e["id"]
                            for e in recent
                            if src["kind"] == "github"
                            and e["title"].startswith(src["name"] + " 发布 ")
                            and e["updated"] < (pub or d.now())
                        ),
                        None,
                    )
                    event_id = d.add(
                        c,
                        d.events,
                        title=title,
                        signature=key,
                        tags=tags,
                        updated=pub or d.now(),
                        parent=parent,
                    )
                    recent.insert(0, dict(id=event_id, signature=key, title=title, updated=pub or d.now()))
                item = d.add(
                    c,
                    d.raw,
                    title=title,
                    url=url,
                    source=src["id"],
                    published=pub,
                    summary=summary,
                    tags=tags,
                    terms=terms,
                    trust=src["trust"],
                    heat=heat,
                    event=event_id,
                    status="已采集",
                    title_key=title_key,
                    fingerprint=fingerprint,
                )
                d.add(c, d.links, event=event_id, item=item)
                added += 1
            ok += int(not error)
            d.edit(
                c,
                d.sources,
                src["id"],
                status="失败" if error else "正常",
                checked=d.now(),
                count=accepted,
                error=error,
            )
    if not ok:
        raise RuntimeError("没有可用来源，请检查订阅和网络")
    return f"成功 {ok}/{len(enabled)} 源，新增 {added}，重复 {duplicate}，失败 {len(enabled) - ok}"
