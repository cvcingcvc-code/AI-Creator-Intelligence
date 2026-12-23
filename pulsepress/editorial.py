"""Evidence, selection, local explainers and independent rule review."""

import re

import db as d
import evidence
import models
import scoring
import writing
from webread import get_bytes
from writing import quality


def lesson_for(ref):
    return writing.select(ref).lesson.materials()


def analyze():
    return scoring.analyze()


def ranked(c):
    return scoring.ranked(c)


def research(tid):
    with d.engine.connect() as c:
        topic = d.one(c, d.topics, id=tid)
        if not topic:
            raise ValueError("所选选题不存在")
        event = d.one(c, d.events, id=topic["event"])
        records = evidence.references(c, event["id"])[event["id"]]
    sources, findings = evidence.study(records, event["analysis"], get_bytes)
    with d.engine.begin() as c:
        d.put(
            c,
            d.notes,
            dict(topic=tid),
            evidence=sources,
            status="待人工核验",
            findings=findings,
            updated=d.now(),
        )
        if not d.one(c, d.articles, topic=tid):
            d.edit(c, d.topics, tid, stage="已研究")
    return f"研究 #{tid} · {sources[0]['status']}"


def compose(e, k, n, platform):
    return writing.compose(e, k, n, platform)


def save(c, aid, **changes):
    old = d.one(c, d.articles, id=aid)
    if d.one(c, d.published, article=aid):
        raise ValueError("已发布内容只读")
    rev = old["rev"] + 1
    d.edit(
        c,
        d.articles,
        aid,
        **changes,
        rev=rev,
        state="待审核",
        updated=d.now(),
        fact_check="待核验",
        review=[],
    )
    snapshot = d.one(c, d.articles, id=aid)
    d.add(c, d.versions, article=aid, rev=rev, snapshot=snapshot)
    d.put(c, d.drafts, dict(article=aid), rev=rev, status="待审核", updated=d.now())
    return rev


def write(tid, platform):
    with d.engine.connect() as c:
        old = d.one(c, d.articles, topic=tid, platform=platform)
        if old:
            return old["id"]
        note = d.one(c, d.notes, topic=tid)
        t = d.one(c, d.topics, id=tid)
        e = d.one(c, d.events, id=t["event"])
        k = d.one(c, d.cards, topic=tid)
        cfg = d.config(c)
        count = c.scalar(
            d.sa.select(d.sa.func.count())
            .select_from(d.articles)
            .where(d.articles.c.created.startswith(d.now()[:10]), d.articles.c.platform == platform)
        )
        if count >= cfg["limits"][3 if platform == "微信" else 4]:
            raise ValueError(platform + " 已达每日创作上限")
    if not note:
        research(tid)
        with d.engine.connect() as c:
            note = d.one(c, d.notes, topic=tid)
    fields = models.improve(note, compose(e, k, note, platform), platform)
    with d.engine.begin() as c:
        aid = d.add(c, d.articles, topic=tid, platform=platform, rev=0)
        save(c, aid, **fields)
        d.edit(c, d.topics, tid, stage="已创作")
        return aid


def review(aid):
    with d.engine.connect() as c:
        original = d.one(c, d.articles, id=aid)
        evidence = d.one(c, d.notes, topic=original["topic"])["evidence"]
    remarks = models.call(
        "REVIEW",
        str(evidence) + "\n" + original["body"],
        750,
        "独立检查逻辑、事实、引用、原创风险、可读性与平台适配。列出待查事项，绝不替人确认。",
    )
    with d.engine.begin() as c:
        a = d.one(c, d.articles, id=aid)
        note = d.one(c, d.notes, topic=a["topic"])
        body = a["body"]
        low, high = quality.bounds(a["platform"])
        checks = [
            ("篇幅", f"{len(body)} 字", low <= len(body) <= high),
            ("资料", note["status"] if note else "缺少来源", a["fact_check"] == "已核验"),
            ("可读性", "段落最长不超过 230 字", max(map(len, body.splitlines())) <= 230),
            ("逻辑", "有提问和验证步骤", "？" in body and any(w in body for w in ["对照", "核对", "检查"])),
            (
                "平台",
                "知识标签与配图",
                "#AI知识" in (a["tags"] + body)
                and len(d.rows(c, d.assets, d.assets.c.article == aid)) >= (2 if low == 800 else 5),
            ),
            ("表达", "检查夸大或虚构经历", not re.search("我实测|我赚|全网第一|100%|绝对有效", body)),
        ]
        prev = d.rows(
            c,
            d.articles,
            (d.articles.c.id != aid) & (d.articles.c.platform == a["platform"]),
            d.articles.c.id.desc(),
            50,
        )
        grams = quality.shards(body)
        lines = quality.paragraphs(body)
        closest = max(
            ((quality.similarity(grams, quality.shards(p["body"])), p["id"]) for p in prev), default=(0, None)
        )
        repeats = sum(any(line in p["body"] for p in prev) for line in lines)
        match = (
            f"与最近 {len(prev)} 篇同平台稿件比较，连续八字重合最高 {closest[0]:.1%}（#{closest[1]}），{repeats} 处长句重复"
            if prev
            else "暂无同平台历史稿件"
        )
        checks.append(("历史重复", match, closest[0] < 0.2 and repeats < 2))
        if a["rev"] != original["rev"]:
            raise ValueError("审核期间稿件已修改")
        if remarks:
            checks.append(("模型意见", remarks[:800], False))
        d.edit(c, d.articles, aid, review=checks)
    return f"#{aid} 规则检查 {sum(bool(ch[2]) for ch in checks)}/{len(checks)}，需人工确认"
