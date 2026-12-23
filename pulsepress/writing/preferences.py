"""Per-platform writing and design preferences. Private originals never enter model prompts."""

from __future__ import annotations

import re
from statistics import median
from typing import Literal

import sqlalchemy as sa
from pydantic import BaseModel, Field, StrictBool, model_validator

import db as d
from artwork.canvas import THEMES, Palette
from draft_history import Conflict
from writing.quality import bounds

Platform = Literal["微信", "小红书"]
Scope = Literal["通用", "微信", "小红书"]
Kind = Literal["标题", "文章", "笔记", "图片"]
SourceKind = Literal["标题", "文章", "笔记"]
DEFAULT_THEME = "薄荷"
MAX_EXAMPLES = 20
COLOR = re.compile(r"^#[a-fA-F0-9]{6}$")
FIELDS = (
    "平均句长",
    "问句数",
    "分段数",
    "使用小标题",
    "段长中位数",
    "标题数",
    "疑问标题数",
    "标题字数中位数",
    "开头提问",
    "总字数",
)


class Choices(BaseModel, extra="forbid"):
    title: Literal["保持推荐", "跟随参考", "问句优先", "陈述优先"] = "保持推荐"
    length: Literal["保持推荐", "跟随参考", "短标题", "信息充分"] = "保持推荐"
    paragraph: Literal["保持原段", "跟随参考", "短段落", "一句一段"] = "保持原段"
    theme: Literal["薄荷", "晴空", "米白", "深蓝"] = "薄荷"
    accent: str = Field(default="", pattern=r"^(#[a-fA-F0-9]{6})?$")
    stats: StrictBool = True
    guide: str = Field(default="", max_length=480)

    @model_validator(mode="after")
    def check(self):
        if any(ord(c) < 32 and c not in "\n\r\t" for c in self.guide):
            raise ValueError("写作偏好包含控制字符")
        return self


def question(text):
    return bool(
        re.search(
            r"[?？]|^(?:为什么|为何|怎么|怎样|如何|能否|可否|要不要|会不会|是否|哪[个些]|什么)|[吗呢么]$",
            text.strip(),
        )
    )


def analyze(text, kind):
    """Return only aggregate numbers/flags. No excerpts, filenames, keywords or examples."""
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    if not lines:
        raise ValueError("请提供自己的原创参考")
    if kind == "标题":
        titles = lines
        body = []
    else:
        first = lines[0]
        starts_with_title = first.startswith("# ") or (
            len(lines) >= 2 and len(first) <= 38 and not first.endswith(("。", "，", "；", "、"))
        )
        titles = [first] if starts_with_title else []
        body = [s for s in lines[int(starts_with_title) :] if not s.startswith(("#", "---", "!["))]
    clean = [re.sub(r"^\s*(?:#+|[-*]|\d+[、.．])\s*", "", t).strip() for t in titles]
    clean = [s for s in clean if s]
    sentences = [s.strip() for s in re.split("[。！？!?\\n]+", text) if s.strip()]
    return {
        "平均句长": round(sum(map(len, sentences)) / max(len(sentences), 1)),
        "问句数": text.count("？") + text.count("?"),
        "分段数": len(body),
        "使用小标题": any(s.startswith("## ") for s in lines),
        "段长中位数": round(median([len(s) for s in body])) if body else 0,
        "标题数": len(clean),
        "疑问标题数": sum(question(s) for s in clean),
        "标题字数中位数": round(median([len(s) for s in clean])) if clean else 0,
        "开头提问": bool(body and question(body[0])),
        "总字数": len(text.strip()),
    }


def properties(record):
    prefs = record["prefs"] or {}
    kind = prefs.get("类别") or ("图片" if "配色" in prefs else "文章")
    if kind == "图片":
        stats = {"配色": [x for x in prefs.get("配色", []) if isinstance(x, str) and COLOR.fullmatch(x)][:4]}
    else:
        stats = {k: prefs[k] for k in FIELDS if type(prefs.get(k)) in (bool, int)}
    return dict(
        rev=prefs.get("版本", 1),
        kind=kind,
        platform=prefs.get("平台", "通用"),
        enabled=prefs.get("启用", True),
        prefs=stats,
    )


def summary(record):
    return {k: record[k] for k in ("id", "name", "created")} | properties(record)


def profiles(c, page=1, size=15):
    t = d.styles.c
    total = c.scalar(sa.select(sa.func.count()).select_from(d.styles))
    pages = max(1, (total + size - 1) // size)
    page = max(1, min(page, pages))
    records = c.execute(
        sa.select(t.id, t.name, t.created, t.prefs)
        .order_by(t.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    ).mappings()
    return dict(items=[summary(rec) for rec in records], total=total, page=page, pages=pages)


def measure(c, platform):
    """Inspect bounded collections of recent active samples; never load content."""
    text = []
    colors = []
    s = d.styles.c
    query = sa.select(s.id, s.prefs).order_by(s.id.desc()).execution_options(yield_per=64)
    with c.execute(query) as cursor:
        for row in cursor.mappings():
            example = properties(row)
            if not example["enabled"] or example["platform"] not in ("通用", platform):
                continue
            if example["kind"] == "图片":
                if len(colors) < 6:
                    colors.extend(example["prefs"]["配色"])
            elif len(text) < MAX_EXAMPLES:
                text.append(example["prefs"])
            if len(text) >= MAX_EXAMPLES and len(colors) >= 6:
                break

    def typical(field):
        vals = [p[field] for p in text if p.get(field, 0) > 0]
        return round(median(vals)) if vals else 0

    titles = sum(v.get("标题数", 0) for v in text)
    questions = sum(v.get("疑问标题数", 0) for v in text)
    paragraphs = sum(bool(v.get("段长中位数")) for v in text)
    return dict(
        samples=len(text),
        titles=titles,
        questions=questions,
        paragraphs=paragraphs,
        sentence=typical("平均句长"),
        length=typical("标题字数中位数"),
        block=typical("段长中位数"),
        opening=sum(bool(v.get("开头提问")) for v in text),
        headings=sum(bool(v.get("使用小标题")) for v in text),
        palette=list(dict.fromkeys(colors))[:6],
    )


def rules(c, platform):
    t = d.style_rules
    rows = d.rows(c, t, t.c.platform == platform, t.c.rev.desc(), 1)
    return (
        rows[0] if rows else dict(platform=platform, rev=0, choices=Choices().model_dump(), action="默认偏好")
    )


def save_rules(c, platform, rev, choices, action):
    previous = rules(c, platform)
    if previous["rev"] != rev:
        raise Conflict("写作偏好已更新，请重新打开")
    if previous["choices"] == choices:
        raise ValueError("与当前偏好完全相同")
    try:
        d.add(c, d.style_rules, platform=platform, rev=rev + 1, choices=choices, action=action)
    except sa.exc.IntegrityError as e:
        raise Conflict("偏好有新版本，请重新打开") from e
    return rev + 1


def resolved(choices, stats, version, platform):
    title = choices.title
    length = choices.length
    para = choices.paragraph
    reasons = []
    if title == "跟随参考":
        n = stats["titles"]
        if n < 3:
            title = "保持推荐"
            reasons.append("参考标题少于 3 条，保留原题型")
        elif stats["questions"] / n >= 0.6:
            title = "问句优先"
            reasons.append(f"{n} 条标题中有 {stats['questions']} 条疑问标题")
        elif stats["questions"] / n <= 0.4:
            title = "陈述优先"
            reasons.append(f"{n} 条标题中有 {n - stats['questions']} 条陈述标题")
        else:
            title = "保持推荐"
            reasons.append("参考标题没有明显题型倾向")
    target = None
    if length == "跟随参考":
        if stats["titles"] >= 3 and stats["length"]:
            target = min(20 if platform == "小红书" else 40, stats["length"])
            reasons.append(f"目标标题约 {target} 字，来自参考中位数")
        else:
            length = "保持推荐"
            reasons.append("标题样本不足，保留原长度")
    if para == "跟随参考":
        if stats["paragraphs"] < 2:
            reasons.append("正文参考少于 2 份，保留原分段")
            para = "保持原段"
        elif stats["block"] <= 30:
            para = "一句一段"
        elif stats["block"] <= 65:
            para = "短段落"
        else:
            para = "保持原段"
    theme = choices.theme
    accent = Palette(theme, choices.accent or THEMES[theme][3]).brand
    if choices.accent and accent != choices.accent.lower():
        reasons.append("已调整强调色以保证文字对比度")
    return dict(
        rev=version,
        platform=platform,
        title=title,
        length=length,
        target=target,
        paragraph=para,
        theme=theme,
        accent=accent,
        match=reasons,
        use_stats=choices.stats,
        guide=bool(choices.guide.strip()),
    )


def plan(c, platform, *, preview=None):
    saved = rules(c, platform)
    choices = preview or Choices(**saved["choices"])
    stats = measure(c, platform)
    effect = resolved(choices, stats, saved["rev"], platform)
    export = []
    if choices.stats and stats["samples"]:
        export = [
            dict(
                参考篇数=stats["samples"],
                典型句长=stats["sentence"],
                典型段长=stats["block"],
                使用小标题的篇数=stats["headings"],
                开头提问篇数=stats["opening"],
                参考标题数=stats["titles"],
                疑问标题数=stats["questions"],
            )
        ]
    return effect, stats, choices.guide.strip(), export


def rank(titles, effect):
    def order(t):
        question_first = effect["title"] == "问句优先"
        mismatch = effect["title"] != "保持推荐" and question(t) != question_first
        if effect.get("target"):
            return (mismatch, abs(len(t) - effect["target"]))
        return mismatch, {"短标题": len(t), "信息充分": -len(t)}.get(effect["length"], 0)

    return sorted(titles, key=order)


def paragraph(text, mode):
    # Preserve dialogue, Markdown, numbers, units and citations. Only insert blank lines.
    if (
        mode == "保持原段"
        or any(ch in text for ch in "《》“”「」【】()（）*[]<>#`|_")
        or text.startswith(("- ", ">", "!"))
    ):
        return text
    parts = re.split(r"(?<=[。！？])(?=\S)", text)
    out = []
    for sentence in parts:
        if mode == "短段落" and out and len(out[-1]) + len(sentence) <= 58:
            out[-1] += sentence
        else:
            out.append(sentence)
    return "\n\n".join(out)


def apply(fields, effect, fact=""):
    titles = rank(fields["titles"], effect)
    body = fields["body"]
    parts = body.split("\n")
    candidate = "\n".join(
        line if fact and fact in line else paragraph(line, effect["paragraph"]) for line in parts
    )
    if (
        len(candidate) > bounds(effect["platform"])[1]
        or (fact and candidate.count(fact) != body.count(fact))
        or candidate.replace("\n", "") != body.replace("\n", "")
    ):
        candidate = body
    info = effect | dict(
        recommended=titles[0],
        title_changed=fields["title"] != titles[0],
        splits=max(0, candidate.count("\n\n") - body.count("\n\n")),
    )
    return fields | dict(titles=titles, title=titles[0], body=candidate), info
