"""Read-only comparisons of source checks. Never confuse an index, an alternate and a primary."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from urllib.parse import urlsplit

import sqlalchemy as sa

import db as d
from catalog import ORIGINAL_FEEDS, describe
from monitor import ORIGINAL, SUCCEEDED, latest

ALL = "全量采集"
SINGLE = "单源复测"
INITIAL = "原有订阅复测"
RECOVERY = "临时失败补采"
LEGACY = "历史多源"
TRANSIENT = {"timeout", "network", "proxy", "unexpected"}
EXPLANATIONS = {
    "proxy_denied": ("云代理拒绝", "确认允许的域名已应用到当前实例。来源站点的状态未知。"),
    "blocked": ("上游拒绝", "检查公开访问范围。不要使用个人登录凭据。"),
    "redirect": ("重定向受限", "核对发布方公开的新地址后再变更订阅。"),
    "rate_limit": ("上游限流", "等待重试时间，再少量读取。"),
    "retry_after": ("等待上游恢复", "上游给出了重试时间，本轮没有发送请求。"),
    "address": ("地址或 DNS", "核对 HTTPS、域名与公开 DNS 解析。"),
    "tls": ("证书错误", "检查系统时间和受信任的证书，不关闭校验。"),
    "not_found": ("链接失效", "检查发布方是否更换了公开订阅链接。"),
    "size": ("内容过大", "尝试使用发布方提供的摘要订阅。"),
    "filtered": ("已被筛选", "检查关键词黑名单与链接有效性。"),
    "empty": ("无可用条目", "检查来源近期是否提供匹配内容。"),
    "parse": ("解析失败", "检查上游格式是否变化。"),
    "timeout": ("连接超时", "稍后仅补采临时失败的订阅。"),
    "network": ("网络异常", "检查网络稳定性后补采。"),
    "proxy": ("代理连接异常", "检查代理是否可用后再试。"),
    "search": ("搜索配置", "检查服务端授权与当日限额。"),
    "http": ("上游响应异常", "检查状态码与上游公告。"),
    "unexpected": ("读取异常", "查看来源检测记录，其他来源仍会采集。"),
    "invalid_data": ("条目格式错误", "请检查订阅返回的日期、标题和链接。"),
}


def temporary(code, status=None):
    return code in TRANSIENT or (code == "http" and status in {408, 500, 502, 503, 504})


def available(row):
    return row["state"] in SUCCEEDED and (row.get("qualified") or 0) > 0


def holds(until):
    if not until:
        return False
    try:
        return datetime.fromisoformat(until) > datetime.now(d.TZ)
    except (ValueError, TypeError):
        return False


def eligible(s, check):
    if not check or not s["enabled"] or s["kind"] == "search" or available(check):
        return False
    if holds((check.get("details") or {}).get("retry_after")):
        return False
    return temporary(check["code"], check.get("status_code"))


def group(c, scope):
    if scope not in (INITIAL, RECOVERY):
        raise ValueError("未知的复测范围")
    sources = d.rows(c, d.sources, d.sources.c.enabled.is_(True), d.sources.c.id)
    if scope == INITIAL:
        return [
            s["id"] for s in sources if describe(s).name in ORIGINAL_FEEDS and describe(s).kind != "custom"
        ]
    checks = latest(c)
    return [s["id"] for s in sources if eligible(s, checks.get(s["id"]))]


def outcome(r):
    if available(r):
        return "备用可用" if r.get("fallback") else "主地址可用"
    if r["state"] == "无匹配":
        return "无匹配"
    return "失败"


def difference(r, previous):
    if not previous:
        return "首次对照"
    was = available(previous)
    now = available(r)
    if was and not now:
        return "转为失败" if r["state"] != "无匹配" else "转为无匹配"
    if not was and now:
        return "恢复可用"
    if now and bool(previous["fallback"]) != bool(r["fallback"]):
        return "切到备用" if r["fallback"] else "主地址恢复"
    if not now and previous["code"] != r["code"]:
        return "原因变化"
    return "无变化"


def details(c, batch):
    t = d.source_checks
    src = d.sources
    stmt = (
        sa.select(t, src.c.name, src.c.url, src.c.kind, src.c.trust)
        .join(src, src.c.id == t.c.source)
        .where(t.c.batch == batch)
        .order_by(t.c.id)
    )
    records = []
    for row in c.execute(stmt).mappings():
        extra = row["details"] or {}
        spec = describe(row)
        primary = extra.get("primary") or {}
        code = primary.get("code") or row["code"]
        label, advice = EXPLANATIONS.get(code, ("", ""))
        attempts = extra.get("attempts", [])
        recovered = any(a.get("retry") for a in attempts)
        attrs = {
            k: row[k]
            for k in (
                "id",
                "source",
                "name",
                "state",
                "code",
                "reason",
                "host",
                "status_code",
                "ms",
                "qualified",
                "added",
                "repeated",
            )
        }
        attrs.update(
            owner=spec.owner,
            attribution=spec.attribution,
            primary_host=urlsplit(row["url"]).hostname,
            original=spec.name in ORIGINAL_FEEDS and spec.kind != "custom",
            fallback=bool(extra.get("fallback")),
            route=extra.get("route", "主地址"),
            label=label,
            advice=advice,
            primary=code,
            until=extra.get("retry_after"),
            newest=extra.get("newest"),
            retried=recovered,
            attempts=[
                {k: a[k] for k in ("host", "http", "error", "ms", "retry", "sampled", "bytes") if k in a}
                for a in attempts
            ],
        )
        attrs["outcome"] = outcome(attrs)
        records.append(attrs)
    return records


def counts(records):
    good = [r for r in records if available(r)]
    direct = sum(not r["fallback"] for r in good)
    empty = sum(r["state"] == "无匹配" for r in records)
    return dict(
        total=len(records),
        available=len(good),
        direct=direct,
        backup=len(good) - direct,
        unchanged=sum(r["code"] == "unchanged" for r in records),
        failed=len(records) - len(good) - empty,
        empty=empty,
        added=sum(r["added"] for r in records),
        repeated=sum(r["repeated"] for r in records),
        publishers=len({r["owner"] for r in good if r["attribution"] in ORIGINAL}),
        hosts=len({r["host"] for r in good if r["host"]}),
        retried=sum(r["retried"] for r in records),
        recovered_on_retry=sum(r["retried"] for r in good),
        problems=dict(Counter((r["label"] or r["code"]) for r in records if not available(r))),
    )


def save(c, batch, scope, started, job=None, *, finished=None):
    records = details(c, batch)
    summary = counts(records)
    d.add(
        c,
        d.batches,
        batch=batch,
        scope=scope,
        job=job,
        started=started,
        finished=finished or d.now(),
        summary=summary,
    )
    return summary


def history(c, page, scope):
    table = d.batches
    if scope not in ("全部", ALL, INITIAL, RECOVERY, SINGLE):
        raise ValueError("未知的检测范围")
    where = (
        table.c.scope.in_([ALL, LEGACY])
        if scope == ALL
        else table.c.scope.in_((SINGLE, "历史单源"))
        if scope == SINGLE
        else table.c.scope == scope
        if scope != "全部"
        else sa.true()
    )
    total = c.scalar(sa.select(sa.func.count()).select_from(table).where(where))
    pages = max(1, (total + 11) // 12)
    page = max(1, min(page, pages))
    q = sa.select(table).where(where).order_by(table.c.id.desc()).limit(12).offset((page - 1) * 12)
    return dict(
        items=[dict(r) for r in c.execute(q).mappings()],
        total=total,
        page=page,
        pages=pages,
        initial=len(group(c, INITIAL)),
        temporary=len(group(c, RECOVERY)),
    )


def compare(c, identifier):
    rec = d.one(c, d.batches, id=identifier)
    if not rec:
        raise ValueError("找不到本轮采集记录")
    records = details(c, rec["batch"])
    t = d.batches
    # Compare scheduled and manual full scans to the last broad scan, never to a small retest.
    before = d.rows(c, t, (t.c.id < identifier) & t.c.scope.in_((ALL, LEGACY)), t.c.id.desc(), 1)
    previous = before[0] if before else None
    old = {r["source"]: r for r in details(c, previous["batch"])} if previous else {}
    groups = defaultdict(list)
    for row in records:
        former = old.get(row["source"])
        row["before"] = former["outcome"] if former else None
        row["change"] = difference(row, former)
        if row["label"]:
            groups[(row["label"], row["advice"])].append(row)
    notes = [
        dict(
            label=label,
            advice=advice,
            count=len(lst),
            hosts=sorted({r["primary_host"] or "" for r in lst}),
            backup=sum(available(r) for r in lst),
        )
        for (label, advice), lst in groups.items()
    ]
    missing = []
    if rec["scope"] in (ALL, LEGACY):
        ids = {r["source"] for r in records}
        missing = [r["name"] for sid, r in old.items() if sid not in ids]
    return dict(
        current=rec,
        previous=previous,
        items=records,
        excluded=missing,
        changes=dict(Counter(r["change"] for r in records)),
        notes=sorted(notes, key=lambda x: -x["count"]),
    )
