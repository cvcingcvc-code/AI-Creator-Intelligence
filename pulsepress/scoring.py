"""Transparent eight-part scoring. Interest is never inferred from mentions or syndication."""

import math
import re
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime

import sqlalchemy as sa

import angles
import db as d
import evidence
import model_mentions
import writing
from correlate import cues, norm, release_info
from ingest import term_rx

LABELS = ["时效性", "来源可信度", "真实关注度", "知识增量", "实用价值", "定位匹配", "视觉潜力", "差异化"]


def recency(ref, clock):
    stamp = ref["published"] or ref["time_hint"]
    if not stamp:
        return 0, "缺少原始发布时间", None
    day_only = len(stamp) == 10
    at = datetime.fromisoformat(stamp)
    age = (clock.date() - at.date()).days if day_only else (clock - at).total_seconds() / 86400
    label = (
        (ref["time_label"] or "发布日期")
        if not ref["published"] or ref["time_label"] == "教程日期"
        else "发布日期"
    )
    context = f"{label} {stamp}"
    if age < 0:
        return 0, context + " · 日期在未来，待核对", None
    if ref["published"]:
        return max(0, 1 - age / 21), context + (" · 精确到日" if day_only else ""), age
    # Recency of a feed update is weaker evidence than the publication of the work itself.
    cap = 0.55 if ref["time_label"] == "条目更新时间" else 0.25
    return cap * max(0, 1 - age / 21), context + f" · 非原始发布日期，权重上限 {cap:.0%}", age


def attention(refs, clock):
    """Only recent platform readings count. No bonus for polling or apparent sentiment."""
    signals = []
    for ref in refs:
        val = ref["heat"]
        if type(val) is not int or not 0 <= val < 2**31:
            continue
        try:
            age = (clock - datetime.fromisoformat(ref["observed"])).total_seconds()
        except (TypeError, ValueError, OverflowError, KeyError):
            continue
        if age < 0 or age > 7 * 86400:
            continue
        if ref["kind"] == "github" and ref["metric"] == "GitHub 版本表态数":
            label = "GitHub 版本表态"
            base = 50
        elif ref["kind"] == "hn" and ref["metric"] == "Hacker News 积分":
            label = "Hacker News 积分"
            base = 300
        else:
            continue
        score = min(1, math.log1p(val) / math.log1p(base))
        if age > 2 * 86400:
            score *= 0.5
            freshness = "超过 48 小时，按一半计"
        else:
            freshness = "48 小时内读取"
        signals.append((score, f"{label} {val} · 对数计分，{base} 封顶 · {freshness}", ref))
    if not signals:
        return 0, "数据不足", []
    signals.sort(key=lambda x: -x[0])
    return (
        signals[0][0],
        "、".join(s[1] for s in signals[:3])
        + (" · 同一事件取最高值" if len(signals) > 1 else " · 仅限此条目"),
        [
            dict(
                value=r["heat"],
                metric=r["metric"],
                url=r["via"] if r["kind"] == "hn" else r["url"],
                observed=r["observed"],
            )
            for _, _, r in signals
        ],
    )


def evaluate(refs, lesson, weights, follows, votes, written, previous, parent, clock, signal):
    lead = refs[0]
    q, concept, steps, detail, case, risk, check = lesson
    proof = evidence.coverage(refs)
    text = " ".join(r["title"] + " " + r["excerpt"] for r in refs[:5])
    matched = [term for term in follows if term_rx(norm(term)).search(norm(text))]
    freshness, date_reason, age = recency(lead, clock)
    attention_score, interest, signals = attention(refs, clock)
    preview = release_info(lead)
    summary = lead["excerpt"]
    informative = summary != lead["title"] and len(summary) >= 40
    tokens = list(dict.fromkeys(k for r in refs for k in r["terms"] if k not in ("github", "开源")))[:5]
    specific = not signal.lesson.manual
    tech_bonus = bool(tokens and informative)
    knowledge = min(
        1,
        0.10
        + 0.35 * informative
        + 0.30 * specific
        + 0.15 * tech_bonus
        + 0.10 * bool(proof["primary"] and proof["candidates"]),
    )
    reasons = [
        ("有摘要" if informative else "详情有限"),
        ("技术切入点为" + concept if specific else "仅可做资料核对"),
    ]
    if tech_bonus:
        reasons.append("匹配术语 " + "、".join(tokens))
    if proof["primary"] and proof["candidates"]:
        reasons.append("可对读媒体与原始说明")
    reasons.append(signal.describe())
    grounded = specific and bool(signal.anchor)
    actionable = grounded and informative
    utility = 0.9 if actionable else 0.55 if grounded else 0.3
    if not grounded:
        case = (
            "核对论文的问题、样本与方法，补足证据后再选择案例"
            if lead["category"] == "论文"
            else "先查本次消息与具体技术的联系，再验证使用场景"
        )
        risk = "现有材料尚不足以把通用示例当作本次进展"

    fit = 0.95 if matched else 0.8 if specific else 0.4
    fit_reason = (
        "命中 " + "、".join(matched)
        if matched
        else ("面向入门实践 · " + concept if specific else "技术关联有限")
    )
    if len(votes) >= 3:
        fit = 0.8 * fit + 0.2 * sum(votes) / (5 * len(votes))
        fit_reason += f" · {len(votes)} 次同源人工评分参与匹配"
    novelty = 0 if written else 0.15 if previous else 0.72 if parent else 1
    novelty_reason = (
        "该事件已创作"
        if written
        else f"相同知识点曾在 {previous[:10]} 创作"
        if previous
        else "有历史版本可追踪"
        if parent
        else "历史无相同事件或已写知识点"
    )
    source_reason = f"{lead['name']} · {lead['channel']} · {proof['status']}"
    trust = lead["trust"] / 15
    if proof["candidates"] and (proof["primary"] or len(proof["candidates"]) > 1):
        trust = min(1, trust + 1 / 15)
        source_reason += " · 有其他报道可对读"
    dimensions = [
        (freshness, date_reason),
        (trust, source_reason),
        (attention_score, interest),
        (knowledge, " · ".join(reasons)),
        (utility, "科普练习 · " + case if grounded else case),
        (fit, fit_reason),
        (0.9 if actionable else 0.5, steps),
        (novelty, novelty_reason),
    ]
    parts = [
        dict(label=label, score=min(limit, max(0, round(limit * part))), max=limit, reason=reason)
        for label, limit, (part, reason) in zip(LABELS, weights, dimensions, strict=True)
    ]
    exclusion = []
    # A release page may outrank its own bilingual notice. Keep a pointer to
    # that notice. A warning on either source still requires human review.
    edition = next((r for r in refs if r.get("parallel_warning")), None)
    if not edition:
        edition = next((r for r in refs if r.get("parallel")), None)
    if edition and edition.get("parallel_warning"):
        exclusion.append("中英文更新存在差别，需人工对照")
    if not lead["eligible"]:
        exclusion.append("只有间接线索")
    if age is None or age > 45:
        exclusion.append("缺少近期时间证据")
    if not informative:
        exclusion.append("说明信息有限")
    if not specific:
        exclusion.append("缺少具体技术切入点")
    elif not signal.anchor:
        exclusion.append("只有项目背景，未在本条材料定位到技术术语")
    if preview:
        exclusion.append("预览版或滚动版本")
    tags = list(dict.fromkeys(tag for r in refs for tag in r["tags"]))
    companies = sorted({r["owner"] for r in refs if r["eligible"]})
    anchors = cues(lead["title"])
    if anchors["uncertain"]:
        exclusion.append("含未确认表述")
    analysis = dict(
        event=lead["title"],
        source=lead["name"],
        attribution=lead["channel"],
        category=lead["category"],
        region=lead["region"],
        language="中文" if re.search(r"[\u4e00-\u9fff]", lead["title"].replace(" 发布 ", "")) else "外文",
        attention=interest,
        signals=signals,
        sentiment="缺少可核实的评论样本，无法判断整体倾向",
        controversy="暂无可验证争议",
        reasoning="编辑推断 · " + risk,
        impact=case,
        field="、".join(tags),
        technology=concept,
        selection=signal.data(),
        steps=steps,
        check=check,
        matched=matched,
        suitable=not exclusion,
        reasons=exclusion,
        coverage=proof,
        owners=companies,
        terms=tokens,
        platform="公众号可展开原理与限制，小红书可拆解操作和误区"
        if not exclusion
        else "建议先核对 · " + "、".join(exclusion),
        written=bool(written),
        previous=previous,
        time=lead["published"] or lead["time_hint"],
        time_label="发布时间" if lead["published"] else lead["time_label"],
        origin=lead["url"],
        observation=lead.get("id"),
        edition_observation=edition and edition["id"],
        bilingual=bool(edition and edition.get("parallel")),
        edition_review=bool(edition and edition.get("parallel_warning")),
    )
    return analysis, parts, tags


def families(grouped, topics, written):
    """Build release and editorial links, skipping unrelated packages and ambiguous dates."""
    chains = defaultdict(list)
    for eid, rows in grouped.items():
        lead = rows[0]
        identity, when = lead["identity"], lead["published"]
        if not identity.startswith("release:") or not when:
            continue
        name = identity.split(":", 2)[1]
        part = (lead["version"] or "").partition("==")
        if part[1]:
            name += "/" + part[0]
        elif "/" in part[0]:
            name += "/" + part[0].rsplit("/", 1)[0]
        tid = topics[eid]["id"] if eid in topics else None
        # A date without time has a range. Do not order it before another release on the same day.
        latest = when + "T~" if len(when) == 10 else when
        chains[name].append((latest, when, eid, tid if tid in written else None))

    parents, series = {}, {}
    for versions in chains.values():
        all_releases, previous_stories = [], []
        for end, begin, event, story in sorted(versions):
            for prior, dest in ((all_releases, parents), (previous_stories, series)):
                index = bisect_left(prior, (begin,))
                if index:
                    dest[event] = prior[index - 1][1]
            all_releases.append((end, event))
            if story:
                previous_stories.append((end, story))
    return parents, series


def analyze():
    with d.engine.begin() as c:
        return score(c)


def score(c, *, only=None):
    # Reuse one transaction for a human choice, its card and its full score history.
    choices = angles.latest(c, only)
    clock = datetime.now(d.TZ)
    cfg = d.config(c)
    follows = [k["word"] for k in d.rows(c, d.keywords) if k["kind"] != "黑名单"]
    grouped = evidence.references(c)
    model_links = model_mentions.peers(grouped, clock.date())
    topics = {t["event"]: t for t in d.rows(c, d.topics)}
    events = {e["id"]: e for e in d.rows(c, d.events)}
    cards = {k["topic"]: k for k in d.rows(c, d.cards)}
    articles = {v["id"]: v for v in d.rows(c, d.articles)}
    written = {a["topic"] for a in articles.values()}
    parents, series = families(grouped, topics, written)
    prior = {}
    for a in articles.values():
        if a["topic"] in cards:
            concept = cards[a["topic"]]["concept"]
            prior[concept] = max(prior.get(concept, ""), a["created"])
    by_topic = {t["id"]: eid for eid, t in topics.items()}
    ratings = defaultdict(list)
    for r in d.rows(c, d.feedback, d.feedback.c.rating.is_not(None)):
        eid = by_topic[articles[r["article"]]["topic"]]
        if eid in grouped:
            ratings[grouped[eid][0]["name"]].append(r["rating"])
    last_scores = sa.select(sa.func.max(d.scores.c.id)).group_by(d.scores.c.topic)
    recent = {s["topic"]: s for s in d.rows(c, d.scores, d.scores.c.id.in_(last_scores))}
    changed = 0
    for eid, refs in grouped.items():
        event = events[eid]
        lead = refs[0]
        topic = topics.get(eid)
        tid = topic and topic["id"]
        if only is not None and tid != only:
            continue
        done = tid in written
        choice = choices.get(tid)
        chosen = angles.resolve(choice, lead)
        signals = writing.choices(lead)
        signal = chosen or writing.recommend(signals, prior)
        lesson = signal.lesson.materials()
        if done and tid in cards:
            old = cards[tid]
            info = event["analysis"] or {}
            signal = writing.select(lead, old["concept"])
            lesson = (
                topic["angle"],
                old["concept"],
                info.get("steps", lesson[2]),
                old["explanation"],
                old["sample"],
                old["caution"],
                info.get("check", lesson[-1]),
            )
        angle, concept, _, detail, case, risk, _ = lesson
        if signal.lesson.manual and not done:
            subject = lead["title_zh"] or lead["title"]
            angle = subject[:34].rstrip() + ("…" if len(subject) > 34 else "") + "，哪些信息还要查？"
        previous = prior.get(concept)
        earlier = series.get(eid)
        parent = parents.get(eid) if lead["identity"].startswith("release:") else event["parent"]
        data, parts, tags = evaluate(
            refs,
            lesson,
            cfg["weights"],
            follows,
            ratings[lead["name"]],
            done,
            previous,
            parent,
            clock,
            signal,
        )
        if eid in model_links:
            data["model_peers"] = model_links[eid]
        data["angle_count"] = sum(1 for a in signals if a.anchor and not a.lesson.manual)
        if choice and choice["lesson"]:
            if chosen:
                data["angle_choice"] = dict(id=choice["id"], selected=choice["created"])
            elif not done:
                data["angle_expired"] = True
                reason = "手选角度的原始材料已变动，请重新选择或恢复自动"
                data["reasons"].append(reason)
                data["suitable"] = False
                data["platform"] = reason
        if earlier:
            data["previous_topic"] = earlier
            parts[-1]["reason"] += " · 可对照同项目的历史稿件"
        total = sum(p["score"] for p in parts)
        updates = dict(analysis=data, tags=tags, parent=parent)
        if not done:
            updates["title"] = lead["title"]
        if any(event[k] != v for k, v in updates.items()):
            d.edit(c, d.events, eid, **updates)
        target = dict(
            angle=angle, score=total, stage="已创作" if done else topic["stage"] if topic else "待研究"
        )
        if not topic:
            tid = d.add(c, d.topics, event=eid, **target)
        elif any(topic[k] != v for k, v in target.items()):
            d.edit(c, d.topics, tid, **target)
        if tid not in recent or recent[tid]["parts"] != parts:
            d.add(c, d.scores, topic=tid, parts=parts, total=total)
            changed += 1
        card = dict(concept=concept, explanation=detail, sample=case, caution=risk)
        if tid not in cards:
            d.add(c, d.cards, topic=tid, **card)
        elif not done and any(cards[tid][k] != v for k, v in card.items()):
            d.edit(c, d.cards, cards[tid]["id"], **card)
    return f"已分析 {len(grouped)} 个事件，更新 {changed} 份评分"


def ranked(c):
    cfg = d.config(c)
    out = []
    # Writing one story removes the same lesson from the next automatic shortlist.
    concepts = set(
        c.scalars(sa.select(d.cards.c.concept).join(d.articles, d.articles.c.topic == d.cards.c.topic))
    )
    owners = defaultdict(int)
    query = (
        sa.select(d.topics, d.events.c.analysis)
        .join(d.events, d.events.c.id == d.topics.c.event)
        .where(d.topics.c.score >= cfg["minimum"], d.topics.c.stage != "已创作")
        .order_by(d.topics.c.score.desc(), d.events.c.updated.desc(), d.topics.c.id.desc())
    )
    more = []
    for row in c.execute(query).mappings():
        topic = dict(row)
        info = topic.pop("analysis")
        if not info or not info["suitable"] or info["technology"] in concepts:
            continue
        if cfg["language"] != "全部" and info.get("language") != cfg["language"]:
            continue
        if cfg["region"] != "全球" and info.get("region") != cfg["region"]:
            continue
        concepts.add(info["technology"])
        owner = next(iter(info.get("owners") or []), info["source"])
        owners[owner] += 1
        if info.get("previous") or owners[owner] > 2:
            more.append(topic)
        else:
            out.append(topic)
    return (out + more)[: cfg["limits"][0]]
