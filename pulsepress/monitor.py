"""Source checks are per-run evidence. Owners, catalogs and download hosts are different units."""

from collections import Counter
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import sqlalchemy as sa

import db as d
from catalog import CATALOG, ORIGINAL_FEEDS, SIBLING_FEEDS, describe, destination

ORIGINAL = {
    "机构声明",
    "项目发布",
    "发行登记",
    "官方教程",
    "预印本",
    "媒体报道",
    "作者评论",
    "会议论文",
    "期刊论文",
    "机构项目",
}
SUCCEEDED = {"正常", "备用可用", "未变化"}


def latest(c):
    t = d.source_checks
    last = sa.select(sa.func.max(t.c.id)).group_by(t.c.source)
    return {r["source"]: r for r in d.rows(c, t, t.c.id.in_(last))}


def metadata(c):
    result = []
    checks = latest(c)
    related = d.observations.c.details["related_to"].as_string()
    counts = dict(
        c.execute(
            sa.select(related, sa.func.count(sa.distinct(d.observations.c.url)))
            .where(related.is_not(None))
            .group_by(related)
        ).all()
    )
    for src in d.rows(c, d.sources, order=d.sources.c.id):
        spec = describe(src)
        check = checks.get(src["id"], {})
        details = check.get("details") or {}
        public = {k: v for k, v in check.items() if k != "details"}
        for key in ("primary", "fallback", "attempts", "retry_after", "samples", "newest", "route"):
            if key in details:
                public[key] = details[key]
        result.append(
            src
            | dict(
                owner=spec.owner,
                initial=spec.kind != "custom" and spec.name in ORIGINAL_FEEDS,
                leads=counts.get(spec.name, 0) if spec.kind != "custom" else 0,
                category=spec.category,
                attribution=spec.attribution,
                region=spec.region,
                primary_host=urlsplit(src["url"]).hostname,
                sample_bytes=spec.sample_bytes,
                check=public,
            )
        )
    current = {
        CATALOG[s["url"]].name: s
        for s in result
        if s["url"] in CATALOG and s["enabled"] and s["status"] in SUCCEEDED and s["count"] and s["check"]
    }
    for s in result:
        s["companions"] = [
            other["id"]
            for name in (SIBLING_FEEDS.get(describe(s).name, ()) if s["initial"] else ())
            if (other := current.get(name))
            and other["owner"] == s["owner"]
            and other["attribution"] in ORIGINAL
        ]
    return result


def overview(sources):
    enabled = [s for s in sources if s["enabled"]]
    available = [s for s in enabled if s["status"] in SUCCEEDED and s["count"] and s["check"]]
    original = [s for s in available if s["attribution"] in ORIGINAL]
    fresh = (datetime.now(d.TZ) - timedelta(days=30)).date().isoformat()
    return dict(
        enabled=len(enabled),
        checked=sum(bool(s["check"]) for s in enabled),
        available=len(available),
        direct=sum(not s["check"].get("fallback") for s in available),
        fallback=sum(bool(s["check"].get("fallback")) for s in available),
        failed=sum(s["status"] in ("失败", "等待限流") for s in enabled),
        empty=sum(s["status"] == "无匹配" for s in enabled),
        owners=sorted({s["owner"] for s in available}),
        publishers=sorted({s["owner"] for s in original}),
        recent_publishers=sorted(
            {s["owner"] for s in original if fresh <= (s["check"].get("newest") or "")[:10] <= d.now()[:10]}
        ),
        hosts=sorted({s["check"].get("host") for s in available if s["check"].get("host")}),
        categories=dict(Counter(s["category"] for s in available)),
        errors=dict(
            Counter(s["check"].get("code", "unknown") for s in enabled if s["status"] in ("失败", "等待限流"))
        ),
    )


def leads(c, source):
    """Show the latest observation per URL alongside its actual research snapshot."""
    spec = describe(source)
    if spec.kind == "custom" or spec.name not in ORIGINAL_FEEDS:
        return []
    o, t, n = d.observations.c, d.topics.c, d.notes.c
    ids = (
        sa.select(
            o.id,
            sa.func.row_number()
            .over(partition_by=o.url, order_by=(o.updated.desc(), o.id.desc()))
            .label("pos"),
        )
        .where(o.details["related_to"].as_string() == spec.name)
        .subquery()
    )
    q = (
        sa.select(
            o.id,
            o.url,
            o.title,
            o.updated,
            o.details,
            d.sources.c.name,
            t.id.label("topic"),
            n.evidence,
            n.updated.label("checked"),
        )
        .select_from(
            d.observations.join(ids, ids.c.id == o.id)
            .join(d.raw, o.item == d.raw.c.id)
            .join(d.sources, o.source == d.sources.c.id)
            .outerjoin(d.topics, t.event == d.raw.c.event)
            .outerjoin(d.notes, n.topic == t.id)
        )
        .where(ids.c.pos == 1)
        .order_by(o.updated.desc(), o.id.desc())
        .limit(10)
    )
    result = []
    for row in c.execute(q).mappings():
        item = dict(row)
        meta = item.pop("details")
        evidence = item.pop("evidence") or []
        snapshot = next(
            (v for v in evidence if v.get("id") == item["id"] and v.get("url") == item["url"]), {}
        )
        if not snapshot:
            item["checked"] = None
            item["result"] = "尚未核对原文"
        elif snapshot.get("title") != item["title"]:
            item["result"] = "线索标题已变化，需重新核对"
        else:
            item["result"] = snapshot.get("status") or "原文待核对"
        result.append(
            item
            | dict(
                destination=destination(spec.name, item["url"]),
                label=meta.get("listed_source"),
                reported=meta.get("time_hint"),
                time_label=meta.get("time_label"),
                via=meta.get("via"),
                paper=next(
                    (
                        url
                        for url in meta.get("citations", [])
                        if spec.name == "arXiv · AI"
                        and url.startswith("https://arxiv.org/abs/")
                        and url != item["url"]
                    ),
                    None,
                ),
            )
        )
    return result
