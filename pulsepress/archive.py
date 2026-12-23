"""Full-library lookup. Natural-language shortcuts are explicit, deterministic rules."""

import re
import unicodedata
from datetime import datetime, timedelta

import sqlalchemy as sa

import db as d

PAGE_SIZE = 20
PLATFORMS = ("全部", "微信", "小红书")
STATES = ("全部", "未发布", "待审核", "已确认", "待手动发布", "已发布")
ALIASES = (
    ("MoE", "混合专家", "mixture of experts"),
    ("RAG", "检索增强生成", "检索增强"),
    ("MCP", "模型上下文协议", "model context protocol"),
    ("LoRA", "低秩适配"),
    ("Agent", "智能体"),
    ("OCR", "文字识别", "文档版面解析"),
    ("上下文长度", "上下文窗口", "context window"),
    ("Token", "词元", "分词与词元"),
    ("语音识别", "ASR"),
    ("HNSW", "向量索引"),
    ("显存", "GPU 内存"),
)


def clean(q):
    if len(q) > 200 or any(ord(c) < 32 for c in q):
        raise ValueError("检索内容最多 200 字，请移除控制字符")
    return unicodedata.normalize("NFKC", q).strip().rstrip("？?。")


def question(q, platform="全部", state="全部", days=0):
    q = clean(q)
    if platform not in PLATFORMS or state not in STATES or not 0 <= days <= 3650:
        raise ValueError("历史筛选条件有误")
    relative = re.match(r"^(?:最近|过去|近)\s*(\d{1,4})\s*天(?:内)?(?:的)?", q)
    if relative:
        days = max(1, min(3650, int(relative[1])))
        q = q[relative.end() :].strip()
    if re.fullmatch(
        r"(哪些内容|有哪些|什么内容|查一下|查看|我)?(已经|以前)?(写过|写了|创作过)?(但|却)?(还|仍然|仍)?(没(有)?发布|未发布|没发过|没发)(过|的)?(稿件|内容|文章|笔记)?",
        q,
    ):
        state = "未发布"
        q = ""
    prefix = re.match(
        r"^(?:我|我们)?(?:之前|以前|过去|曾经)?(?:有没有|是否|有没)?(?:讲过|介绍过|写过|聊过|提到过|说过|做过)(?:关于)?\s*",
        q,
    )
    if prefix:
        q = q[prefix.end() :].strip().removesuffix("吗").strip()
    if q and q.endswith(("讲过吗", "写过吗", "介绍过吗")):
        q = re.sub(r"(?:以前|之前|有)?(?:讲过吗|写过吗|介绍过吗)$", "", q).strip()
    terms = next((group for group in ALIASES if q.casefold() in [v.casefold() for v in group]), ())
    variants = list(dict.fromkeys([q] + [v for v in terms if v.casefold() != q.casefold()])) if q else []
    return dict(q=q, variants=variants, days=days, state=state, platform=platform)


def conditions(info):
    table = d.articles.c
    if info["platform"] != "全部":
        yield table.platform == info["platform"]
    if info["state"] == "未发布":
        yield table.state != "已发布"
    elif info["state"] != "全部":
        yield table.state == info["state"]
    if info["days"]:
        start = (datetime.now(d.TZ) - timedelta(days=info["days"] - 1)).date()
        yield table.created >= start.isoformat()


def locate(c, info):
    table = d.articles.c
    for n, term in enumerate(info["variants"]):
        if len(term) >= 3 and c.dialect.name == "sqlite":
            # The entire user value is a literal FTS5 phrase. No MATCH operators from input.
            sql = sa.text(f"SELECT rowid FROM library WHERE library MATCH :q{n}").bindparams(
                **{f"q{n}": '"' + term.replace('"', '""') + '"'}
            )
            yield table.id.in_(sql)
        else:
            yield table.title.icontains(term, autoescape=True) | table.body.icontains(term, autoescape=True)
        for field in (table.intro, table.tags, d.cards.c.concept):
            yield field.icontains(term, autoescape=True)


def select_rows():
    return sa.select(d.articles, d.cards.c.concept, d.cards.c.explanation).select_from(
        d.articles.outerjoin(d.cards, d.cards.c.topic == d.articles.c.topic)
    )


def contextualize(c, rows, info):
    if not rows:
        return []
    covers = dict(
        c.execute(
            sa.select(d.assets.c.article, d.assets.c.id).where(
                d.assets.c.article.in_([r["id"] for r in rows]), d.assets.c.position == 0
            )
        ).all()
    )
    output = []
    for article in rows:
        record = {
            k: article[k]
            for k in ("id", "topic", "platform", "title", "created", "updated", "state", "rev", "concept")
        }
        if "similarity" in article:
            record.update({key: article[key] for key in ("similarity", "cue", "bonus")})
        record["cover"] = covers.get(article["id"])
        record["snippet"] = article["intro"] or (article["body"] or "")[:140]
        record["match"] = ""
        for field, title in (
            ("title", "标题"),
            ("concept", "知识点"),
            ("intro", "摘要"),
            ("tags", "标签"),
            ("body", "正文"),
        ):
            value = re.sub(r"\s+", " ", article[field] or "")
            for term in info["variants"]:
                start = value.casefold().find(term.casefold())
                if start < 0:
                    continue
                record["match"] = title + " · " + term
                if field == "body":
                    first = max(0, start - 32)
                    record["snippet"] = (
                        ("…" if first else "")
                        + value[first : first + 125]
                        + ("…" if first + 125 < len(value) else "")
                    )
                break
            if record["match"]:
                break
        output.append(record)
    return output


def find(c, info, page=1, *, compact=True):
    stmt = select_rows().where(*conditions(info))
    if info["variants"]:
        stmt = stmt.where(sa.or_(*locate(c, info)))
    total = c.scalar(
        sa.select(sa.func.count()).select_from(stmt.with_only_columns(d.articles.c.id).subquery())
    )
    size = PAGE_SIZE if compact else 100
    pages = max(1, (total + size - 1) // size)
    page = max(1, min(page, pages))
    results = (
        c.execute(
            stmt.order_by(d.articles.c.updated.desc(), d.articles.c.id.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        .mappings()
        .all()
    )
    return dict(
        matches=contextualize(c, results, info) if compact else [dict(v) for v in results],
        total=total,
        pages=pages,
        page=page,
        terms=info,
        semantic=False,
    )
