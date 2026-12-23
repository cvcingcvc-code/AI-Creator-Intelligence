"""Evidence, selection, local explainers and independent rule review."""

import re

import db as d
import evidence
import scoring
import writing
from webread import get_bytes
from writing import production, quality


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
    fields, record = production.generate(tid, e, k, note, platform, compose(e, k, note, platform))
    with d.engine.begin() as c:
        aid = d.add(c, d.articles, topic=tid, platform=platform, rev=0)
        rev = save(c, aid, **fields)
        d.add(c, d.origins, article=aid, rev=rev, **record)
        d.edit(c, d.topics, tid, stage="已创作")
        return aid


def review(aid, *, automatic=True, reuse=False, expected=None):
    with d.engine.connect() as c:
        original = d.one(c, d.articles, id=aid)
        if not original or original["state"] == "已发布":
            raise ValueError("稿件不存在或已发布")
        if expected is not None and original["rev"] != expected:
            raise ValueError("版本已变化，未发送审核")
        note = production.sources(c, original)
        if not note:
            raise ValueError("缺少研究记录")
        previous = production.summary(c, original)["review"]
    if reuse:
        remarks = next((v for k, v, _ in (original["review"] or []) if k == "模型意见"), None)
        trace = (previous["result"] if previous else {}) | {"reused": True}
    elif automatic and previous and original["review"]:
        return f"#{aid} 已有本版审核，未重复调用"
    else:
        remarks, trace = production.review_text(original, note, automatic=automatic)
    with d.engine.begin() as c:
        a = d.one(c, d.articles, id=aid)
        body = a["body"]
        low, high = quality.bounds(a["platform"])
        checks = [
            ("篇幅", f"{len(body)} 字", low <= len(body) <= high),
            (
                "资料",
                "已由用户核验本版" if a["fact_check"] == "已核验" else "待用户核对本版资料",
                a["fact_check"] == "已核验",
            ),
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
        if (
            a["rev"] != original["rev"]
            or a["state"] == "已发布"
            or (not reuse and a["fact_check"] != original["fact_check"])
        ):
            raise ValueError("审核期间稿件已修改")
        if remarks:
            checks.append(("模型意见", remarks[:800], False))
        condition = (
            (d.articles.c.id == aid)
            & (d.articles.c.rev == original["rev"])
            & (d.articles.c.state != "已发布")
            & (d.articles.c.fact_check == a["fact_check"])
        )
        if c.execute(d.articles.update().where(condition).values(review=checks)).rowcount != 1:
            raise ValueError("审核期间稿件已修改")
        d.add(
            c, d.review_runs, article=aid, rev=a["rev"], checks=checks, result=trace, usage=trace.get("usage")
        )
    return f"#{aid} 规则检查 {sum(bool(ch[2]) for ch in checks[:7])}/7，需人工确认"
