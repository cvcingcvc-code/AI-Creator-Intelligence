"""Evidence, selection, local explainers and independent rule review."""

import angles
import db as d
import draft_history as history
import evidence
import scoring
import verification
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
        peers = evidence.other_projects(c, event["analysis"])
    sources, findings = evidence.study(records, event["analysis"], get_bytes, peers)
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


def save(c, aid, *, purpose="修改文字", source_rev=None, watermark=None, **changes):
    history.available(c, aid)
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
    history.capture(c, snapshot, purpose, source_rev, watermark)
    c.execute(
        d.distribution.update()
        .where(
            d.distribution.c.article == aid,
            d.distribution.c.status == "待手动发布",
            d.distribution.c.channel == "手动",
            d.distribution.c.rev < rev,
        )
        .values(status="已被新版替代", updated=d.now())
    )
    d.put(c, d.drafts, dict(article=aid), rev=rev, status="待审核", updated=d.now())
    return rev


def write(tid, platform):
    with d.engine.connect() as c:
        old = d.one(c, d.articles, topic=tid, platform=platform)
        if old:
            return old["id"]
        t = d.one(c, d.topics, id=tid)
        if not t:
            raise ValueError("所选选题不存在")
        e = d.one(c, d.events, id=t["event"])
        k = d.one(c, d.cards, topic=tid)
        sibling = d.one(c, d.articles, topic=tid)
        note = production.sources(c, sibling) if sibling else d.one(c, d.notes, topic=tid)
        selection = angles.latest(c, tid).get(tid)
        refs = evidence.references(c, t["event"])[t["event"]]
        lead = note["evidence"][0] if sibling and note and note.get("evidence") else refs[0] if refs else None
        if selection and selection["lesson"]:
            choice = angles.resolve(selection, lead)
            if not choice or choice.lesson.concept != k["concept"]:
                raise history.Conflict("手选角度与资料不一致，请先重新选择或恢复自动")
        if not sibling and not angles.fresh(note, refs):
            note = None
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
    if selection and selection["lesson"]:
        record["context"]["selected_angle"] = dict(
            id=selection["id"],
            created=selection["created"],
            field=selection["field"],
            anchor=selection["anchor"],
        )
    if sibling:
        record["context"]["paired_article"] = sibling["id"]
    with d.engine.begin() as c:
        aid = d.add(c, d.articles, topic=tid, platform=platform, rev=0)
        rev = save(c, aid, purpose="生成初稿", **fields)
        d.add(c, d.origins, article=aid, rev=rev, **record)
        d.edit(c, d.topics, tid, stage="已创作")
        return aid


def review(aid, *, automatic=True, expected=None):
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
    if automatic and previous and original["review"]:
        return f"#{aid} 已有本版审核，未重复调用"
    remarks, trace = production.review_text(original, note, automatic=automatic)
    with d.engine.begin() as c:
        return store_checks(c, original, remarks, trace)


def recheck(c, aid):
    """Refresh local checks in the same transaction as the human decision."""
    current = d.one(c, d.articles, id=aid)
    previous = production.summary(c, current)["review"]
    checks = previous["checks"] if previous else []
    remarks = next((v for k, v, _ in checks if k == "模型意见"), None)
    trace = (previous["result"] if previous else {}) | dict(reused=True)
    return store_checks(c, current, remarks, trace)


def store_checks(c, original, remarks, trace):
    aid = original["id"]
    a = d.one(c, d.articles, id=aid)
    body = a["body"]
    facts = verification.report(c, a)
    expression = facts["pending"]
    platform = a["platform"]
    labels = "#AI知识" in a["tags"] + body
    image_count = len(d.rows(c, d.assets, d.assets.c.article == aid))
    title_size = len(a["title"])
    fit = labels and (
        image_count >= 2 and title_size <= 64
        if platform == "微信"
        else 5 <= image_count <= 8 and title_size <= 20
    )
    longest = max(map(len, body.splitlines()), default=0)
    question = "？" in body
    practice = any(
        w in body for w in ["对照", "核对", "检查", "试试", "假设", "比如", "试着", "练习", "试一", "尝试"]
    )

    low, high = quality.bounds(a["platform"])
    checks = [
        ("篇幅", f"{len(body)} 字", low <= len(body) <= high),
        (
            "资料",
            "已由用户核验本版" if a["fact_check"] == "已核验" else "待用户核对本版资料",
            a["fact_check"] == "已核验",
        ),
        ("可读性", f"最长一行 {longest} 字，建议不超过 230 字", longest <= 230),
        (
            "逻辑",
            "提问和练习词均已找到，仍须人工检查因果"
            if question and practice
            else "检查是否有互动问题和可操作的练习",
            question and practice,
        ),
        (
            "平台",
            f"标题 {title_size} 字 · 配图 {image_count} 张 · {'有知识标签' if labels else '缺少知识标签'}",
            fit,
        ),
        (
            "表达",
            f"{expression} 处待核对，请查看事实核对" if expression else "规则没有未处理的提示，仍需人工复查",
            expression == 0,
        ),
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
    if a["rev"] != original["rev"] or a["state"] == "已发布" or a["fact_check"] != original["fact_check"]:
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
    d.add(c, d.review_runs, article=aid, rev=a["rev"], checks=checks, result=trace, usage=trace.get("usage"))
    return f"#{aid} 规则检查 {sum(bool(ch[2]) for ch in checks[:7])}/7，需人工确认"
