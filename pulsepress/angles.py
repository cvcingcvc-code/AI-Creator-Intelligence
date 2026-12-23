"""Human topic choices tied to literal evidence. The automatic shortlist retains its quotas."""

import hashlib
import json

import sqlalchemy as sa
from pydantic import BaseModel, Field

import db as d
import writing
from draft_history import Conflict


class Choice(BaseModel, extra="forbid"):
    key: str = Field(pattern=r"^[a-z_]{0,48}$")
    revision: str = Field(pattern="^[a-f0-9]{64}$")


def signature(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def fingerprint(ref):
    # Volatile heat and collection timestamps are irrelevant to the editorial evidence.
    return signature(
        [
            ref.get(k)
            for k in (
                "id",
                "name",
                "channel",
                "title",
                "url",
                "excerpt",
                "published",
                "version",
                "parallel_warning",
            )
        ]
    )


def latest(c, tid=None):
    table = d.angle_history
    ids = sa.select(sa.func.max(table.c.id)).group_by(table.c.topic)
    if tid is not None:
        ids = ids.where(table.c.topic == tid)
    return {row["topic"]: row for row in d.rows(c, table, table.c.id.in_(ids))}


def available(ref):
    return {a.lesson.key: a for a in writing.choices(ref) if a.anchor and not a.lesson.manual}


def resolve(record, lead, options=None):
    if not record or not record["lesson"] or not lead or record["fingerprint"] != fingerprint(lead):
        return None
    option = (options if options is not None else available(lead)).get(record["lesson"])
    if (
        option
        and option.anchor == record["anchor"]
        and option.field == record["field"]
        and option.lesson.concept == record["concept"]
    ):
        return option
    return None


def history(c, tid, concepts):
    a, card = d.articles.c, d.cards.c
    rows = (
        sa.select(a.id, a.platform, a.title, a.state, a.created, card.concept)
        .join(d.cards, card.topic == a.topic)
        .where(card.concept.in_(concepts), a.topic != tid)
        .order_by(a.id.desc())
    )
    by_concept = {}
    for row in c.execute(rows).mappings():
        group = by_concept.setdefault(row["concept"], dict(count=0, recent=[]))
        group["count"] += 1
        if group["count"] <= 3:
            group["recent"].append(dict(row))
    return by_concept


def inspect(c, tid, refs, card):
    lead = refs[0] if refs else None
    options = available(lead) if lead else {}
    table = d.angle_history
    log = d.rows(c, table, table.c.topic == tid, table.c.id.desc(), 6)
    record = log[0] if log else None
    locked = bool(c.scalar(sa.select(d.articles.c.id).where(d.articles.c.topic == tid).limit(1)))
    chosen = resolve(record, lead, options)
    pinned = bool(record and record["lesson"])
    previous = history(c, tid, [a.lesson.concept for a in options.values()]) if options else {}
    current = card["concept"] if card else ""
    refs_key = fingerprint(lead) if lead else ""
    out = []
    for option in options.values():
        lesson = option.lesson
        text = lead["title"] if option.field == "题名" else lead["excerpt"]
        at = text.index(option.anchor)
        start, end = max(0, at - 38), at + len(option.anchor) + 54
        out.append(
            option.data()
            | dict(
                active=lesson.concept == current,
                quote=("…" if start else "") + text[start:end] + ("…" if end < len(text) else ""),
                wx=lesson.wx[0],
                xhs=lesson.xhs[0],
                example=lesson.example,
                risk=lesson.risk,
                history=previous.get(lesson.concept, dict(count=0, recent=[])),
            )
        )
    return dict(
        options=out,
        concept=current,
        locked=locked,
        pinned=pinned,
        expired=bool(pinned and not chosen),
        log=log,
        revision=signature([tid, current, refs_key, record and record["id"], previous, locked]),
    )


def choose(c, tid, refs, card, data):
    state = inspect(c, tid, refs, card)
    if state["locked"]:
        raise Conflict("已经有稿件，保留创作时选用的角度")
    if data.revision != state["revision"]:
        raise Conflict("资料、选题或同类历史已变化，请重新打开选题")
    if not refs:
        raise Conflict("本选题缺少来源，先重新分析")
    lead = refs[0]
    option = available(lead).get(data.key)
    if data.key and not option:
        raise ValueError("请选择原始题名或摘要明确支持的角度")
    last = state["log"][0] if state["log"] else None
    if not state["expired"] and (last["lesson"] if last else "") == data.key:
        return False
    d.add(
        c,
        d.angle_history,
        topic=tid,
        lesson=data.key,
        concept=option.lesson.concept if option else "",
        field=option.field if option else "",
        anchor=option.anchor if option else "",
        reference=lead["id"],
        fingerprint=fingerprint(lead),
    )
    return True


def fresh(note, refs):
    return bool(
        note and note.get("evidence") and refs and fingerprint(note["evidence"][0]) == fingerprint(refs[0])
    )
