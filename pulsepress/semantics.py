"""Explicit, bounded embedding batches. Search never builds a document index as a side effect."""

from __future__ import annotations

import hashlib
import math

import sqlalchemy as sa

import archive
import db as d
import models
import providers
import retrieval_terms
from draft_history import Conflict

MAX_BATCH = 12
FORMAT = "p4"


def fingerprint(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def identity(ep):
    # Bind the user's data transfer confirmation to the exact model, server and declared price.
    return fingerprint("|".join((ep.signature, ep.url, ep.model, str(ep.rate))))


def document(a):
    """Keep the text selection deterministic across visual edits, approvals and restarts."""
    # Keep unsummarized body text, style references and private notes out of the embedding prompt.
    concept = a.get("concept") or ""
    heading = (concept + "。" if concept else "") + a["title"]
    choices = [s[:50] for s in (a.get("titles") or []) if isinstance(s, str) and s != a["title"]]
    fields = (
        heading,
        "。".join(choices[:4])[:110],
        (a.get("explanation") or "")[:160],
        (a["intro"] or "")[:90],
        retrieval_terms.VOCABULARY.get(concept, ""),
        (a.get("tags") or "")[:50],
    )
    return "\n".join(s for s in fields if s)[:470]


def profile(ep):
    return f"{FORMAT}.{fingerprint(ep.signature + '|' + ep.url + '|' + ep.model)}."


def encode_key(ep, text):
    return profile(ep) + fingerprint(text)


def articles(c, info):
    t = d.articles.c
    stmt = (
        archive.select_rows()
        .with_only_columns(
            t.id, t.rev, t.title, t.titles, t.intro, t.tags, d.cards.c.concept, d.cards.c.explanation
        )
        .where(*archive.conditions(info))
        .order_by(t.updated.desc(), t.id.desc())
    )
    return c.execute(stmt).mappings()


def inspect(c, ep, info):
    """Read identifiers and hashes only from the vector table. Do not load the vector corpus."""
    t = d.vectors.c
    ids = {
        (v.article, v.model): v.id
        for v in c.execute(sa.select(t.id, t.article, t.model).where(t.model.like(profile(ep) + "%")))
    }
    missing = []
    indexed = {}
    for a in articles(c, info):
        text = document(a)
        key = encode_key(ep, text)
        found = ids.get((a["id"], key))
        if found:
            indexed[a["id"]] = (found, key, a["concept"])
        else:
            missing.append([a["id"], a["rev"], key, len(text.encode()) + 128])
    return indexed, missing


def inventory(c):
    ep = providers.selection(c, "EMBED")
    cfg = d.config(c)
    usage = providers.daily(c)
    configured = bool(ep and ep.configured and not ep.errors)
    blocked = providers.reason(c, ep, cfg, usage) if configured else "未配置可用的向量模型"
    if configured:
        indexed, missing = inspect(c, ep, archive.question(""))
        total = len(indexed) + len(missing)
    else:
        indexed, missing = {}, []
        total = c.scalar(sa.select(sa.func.count()).select_from(d.articles))
    batch = missing[:MAX_BATCH]
    # Show the exact bounded payload before asking for remote transfer confirmation.
    preview = []
    if batch:
        excerpts = {
            a["id"]: a
            for a in c.execute(
                archive.select_rows().where(d.articles.c.id.in_([x[0] for x in batch]))
            ).mappings()
        }
        for aid, rev, key, _ in batch:
            a = excerpts.get(aid)
            if not a or a["rev"] != rev or encode_key(ep, document(a)) != key:
                raise Conflict("索引材料刚刚更新，请刷新后重试")
            preview.append(dict(article=aid, platform=a["platform"], rev=rev, content=document(a)))
    cost = sum(item[3] for item in batch)
    target = identity(ep) if configured else ""
    # The digest protects against outdated views. It is not an authorization token.
    ticket = fingerprint(target + str(batch)) if batch else ""
    t = d.runs
    recent = d.rows(c, t, t.c.kind == "语义索引", t.c.id.desc(), 1)
    job = {k: recent[0][k] for k in ("id", "status", "error", "log")} if recent else None
    return dict(
        ready=not blocked,
        blocked=blocked,
        configured=configured,
        target=target,
        ticket=ticket,
        preview=preview,
        model=ep.model if configured else "",
        host=ep.host if configured else "",
        local=bool(ep and ep.local),
        total=total,
        indexed=len(indexed),
        missing=total - len(indexed),
        batch=len(batch),
        limit=MAX_BATCH,
        tokens=cost,
        estimate=round(cost * ep.rate / 1e6, 10) if configured else 0,
        remaining=max(0, cfg["tokens"] - usage["tokens"]),
        job=job,
    ), batch


def prepare_batch(c, ticket, allow_remote):
    state, batch = inventory(c)
    if not state["ready"]:
        raise ValueError(state["blocked"])
    if not batch:
        raise ValueError("当前没有需要补齐的稿件")
    if state["ticket"] != ticket:
        raise Conflict("待索引稿件或模型已变化，请刷新后再确认")
    if not state["local"] and not allow_remote:
        raise ValueError("请先确认向指定模型发送稿件节选及费用")
    return dict(target=state["target"], batch=batch, allow_remote=not state["local"])


def active(c, target, allow_remote):
    ep = providers.selection(c, "EMBED")
    if not ep or not ep.configured or ep.errors or identity(ep) != target:
        raise ValueError("索引模型配置发生变化，请重新确认")
    if not ep.local and not allow_remote:
        raise ValueError("尚未确认外部模型，不会发送任何内容")
    return ep


def build(params, jid, checkpoint):
    """Each completed item is durable before the next request. A replay skips earlier items."""
    batch = params.get("batch") or []
    if not 0 < len(batch) <= MAX_BATCH:
        raise ValueError("索引批次无效")
    added = existing = stale = 0
    for aid, rev, key, _ in batch:
        checkpoint()
        with d.engine.connect() as c:
            ep = active(c, params.get("target"), params.get("allow_remote") is True)
            if d.one(c, d.vectors, article=aid, model=key):
                existing += 1
                continue
            article = c.execute(archive.select_rows().where(d.articles.c.id == aid)).mappings().first()
            if not article or article["rev"] != rev or encode_key(ep, document(article)) != key:
                stale += 1
                continue
            text = document(article)
        trace = {}
        value = models.call("EMBED", text, expected=ep, operation=f"index/{jid}/{aid}/{key}", trace=trace)
        if value is None:
            raise ValueError(
                f"本次已有 {added + existing} 篇可用，停止本批 · " + trace.get("reason", "模型未响应")
            )
        with d.engine.begin() as c:
            d.put(c, d.vectors, dict(article=aid, rev=rev, model=key), embedding=value)
        added += 1
    return f"已建立 {added} 篇，复用 {existing} 篇，稿件有变跳过 {stale} 篇"


def nearest(c, info, ep, q, *, enrich=True):
    """Cosine ranking for SQLite/PostgreSQL. Stream vectors, retain only the best ten."""
    import heapq

    indexed, missing = inspect(c, ep, info)
    if not indexed:
        return [], 0, len(missing), 0
    requested = {identity for identity, _, _ in indexed.values()}
    cues = retrieval_terms.cues(info["q"]) if enrich else {}
    norm = math.hypot(*q)
    hits = []
    bad = 0
    t = d.vectors.c
    stmt = (
        sa.select(t.id, t.article, t.embedding)
        .where(t.model.like(profile(ep) + "%"))
        .execution_options(yield_per=96)
    )
    for vector in c.execute(stmt):
        if vector.id not in requested:
            continue
        v = vector.embedding
        if not models.valid_vector(v) or len(q) != len(v):
            bad += 1
            continue
        score = sum(x * y for x, y in zip(q, v, strict=True)) / (norm * math.hypot(*v))
        score = max(-1.0, min(score, 1.0))
        bonus, cue = cues.get(indexed[vector.article][2], (0, ""))
        entry = (score + bonus, score, vector.article, cue, bonus)
        if len(hits) < 10:
            heapq.heappush(hits, entry)
        else:
            heapq.heappushpop(hits, entry)
    rows = {
        r["id"]: dict(r)
        for r in c.execute(
            archive.select_rows().where(d.articles.c.id.in_([v[2] for v in hits]), *archive.conditions(info))
        ).mappings()
    }
    matched = []
    for _, score, aid, cue, bonus in sorted(hits, reverse=True):
        if a := rows.get(aid):
            if encode_key(ep, document(a)) != indexed[aid][1]:
                continue
            matched.append(a | dict(similarity=round(score, 4), cue=cue, bonus=bonus))
    return archive.contextualize(c, matched, info), len(indexed) - bad, len(missing), bad


def lookup(info, *, target="", allow_remote=False, request_id="", enrich=True):
    query = info["q"]
    if not query:
        raise ValueError("请输入检索内容")
    with d.engine.connect() as c:
        ep = providers.selection(c, "EMBED")
        fallback = archive.find(c, info)
        if not ep or not ep.configured or ep.errors:
            return fallback | dict(message="未配置可用的向量模型，已用全文搜索")
        if target and identity(ep) != target:
            raise Conflict("模型配置已变，请先刷新")
        if message := providers.reason(c, ep, d.config(c), providers.daily(c)):
            return fallback | dict(message=message + "，已用全文搜索")
        indexed, _ = inspect(c, ep, info)
        if not indexed:
            return fallback | dict(message="范围内没有可用索引，已用全文搜索")
        if not ep.local and not (allow_remote and target and request_id):
            raise ValueError("需确认外发检索词及本次模型请求")
    prompt = query
    trace = {}
    q = models.call(
        "EMBED",
        prompt,
        expected=ep,
        trace=trace,
        operation="query/" + request_id if request_id else None,
    )
    if not q:
        return fallback | dict(message=trace.get("reason", "向量查询失败") + "，已用全文搜索")
    with d.engine.connect() as c:
        current = providers.selection(c, "EMBED")
        if not current or identity(current) != identity(ep):
            raise Conflict("向量模型已切换，请刷新")
        results, count, missing, bad = nearest(c, info, ep, q, enrich=enrich)
    if not results:
        return fallback | dict(message="没有兼容的向量，已用全文搜索")
    msg = f"已比较 {count} 篇，按相关性显示前 {len(results)} 篇"
    if missing or bad:
        msg += f"，未索引 {missing} 篇，向量不兼容 {bad} 篇"
    return dict(
        matches=results,
        total=len(results),
        compared=count,
        enrich=enrich,
        missing=missing,
        bad=bad,
        semantic=True,
        page=1,
        pages=1,
        message=msg,
        terms=info,
    )
