"""Direct, item-level platform counters. A read is not a user or an opinion."""

import re
from collections import Counter
from datetime import datetime, timedelta
from urllib.parse import unquote, urlsplit

import sqlalchemy as sa

import db as d

METRICS = {"github": "GitHub 版本表态数", "hn": "Hacker News 积分"}
REACTIONS = ("+1", "-1", "laugh", "hooray", "confused", "heart", "rocket", "eyes")
DIRECTIONS = ("增加", "减少", "持平", "单次")
SIZE = 8
DETAIL = 24


def number(v):
    return type(v) is int and 0 <= v < 2**31


def reactions(raw):
    """Keep the reported total. Display a breakdown only if all eight buckets reconcile."""
    if not isinstance(raw, dict) or not number(raw.get("total_count")):
        return None, None
    total = raw["total_count"]
    parts = {k: raw.get(k) for k in REACTIONS}
    if not all(map(number, parts.values())) or sum(parts.values()) != total:
        return total, None
    return total, parts


def measurement(spec, url, details):
    value = details.get("heat")
    if not number(value) or spec.kind not in METRICS or details.get("metric") != METRICS[spec.kind]:
        return None
    point = dict(kind=spec.kind, value=value, breakdown=None, comments=None)
    if spec.kind == "github":
        # Tag names can be reused. Compare only the same public release ID.
        number_id = details.get("release_id")
        loc = urlsplit(url)
        path, marker, version = loc.path.partition("/releases/tag/")
        if not (
            type(number_id) is int
            and 0 < number_id < 2**63
            and loc.hostname == "github.com"
            and path.casefold() == ("/" + spec.project).casefold()
            and marker
            and version
            and unquote(version) == details.get("version")
        ):
            return None
        buckets = details.get("reactions")
        point.update(
            target=str(number_id),
            url=url,
            breakdown=reactions({**buckets, "total_count": value})[1] if isinstance(buckets, dict) else None,
        )
    else:
        # Different HN threads may link to the same story and must never be summed.
        link = details.get("via") or ""
        match = re.fullmatch(r"https://news\.ycombinator\.com/item\?id=([1-9][0-9]{0,18})", link)
        if not match:
            return None
        count = details.get("comments")
        point.update(target=match[1], url=link, comments=count if number(count) else None)
    return point


def save(c, check, rows):
    """One sample per platform object per successful response. Reject conflicting duplicates."""
    selected = {}
    for row in rows:
        if not (p := row.get("point")):
            continue
        key = p["target"]
        if key in selected and selected[key] != p:
            selected[key] = None
        else:
            selected[key] = p
    for point in selected.values():
        if point:
            d.add(c, d.activity_samples, check_id=check, **point)


def period(days, clock=None):
    if days not in (1, 7, 30):
        raise ValueError("仅支持 1、7 或 30 天")
    now = clock or datetime.now(d.TZ)
    return (now - timedelta(days=days)).isoformat(timespec="seconds"), now.isoformat(timespec="seconds")


def summary(c, bounds, kind=None, event=None):
    """Compare first and last points only inside the selected rolling window.

    Compute boundaries in SQL so repeated daily snapshots need not be sent to Python.
    Tie breaking is deterministic. Identical wall-clock seconds cannot show a trend.
    """
    a = d.activity_samples
    x = a.c
    ob = d.observations.c
    raw = d.raw.c
    filters = [x.created.between(*bounds)]
    base = a
    if kind:
        filters.append(x.kind == kind)
    if event is not None:
        base = base.join(d.observations, ob.id == x.observation).join(d.raw, raw.id == ob.item)
        filters.append(raw.event == event)
    group = (x.observation, x.kind, x.target)
    first = sa.func.first_value(x.id).over(partition_by=group, order_by=(x.created, x.id))
    last = sa.func.row_number().over(partition_by=group, order_by=(x.created.desc(), x.id.desc()))
    counts = sa.func.count().over(partition_by=group)
    windows = (
        sa.select(x.id, first.label("start"), last.label("rn"), counts.label("samples"))
        .select_from(base)
        .where(*filters)
        .subquery()
    )
    start = a.alias("initial")
    sc = d.sources.c
    q = (
        sa.select(
            x.id,
            x.kind,
            x.url,
            x.value,
            x.breakdown,
            x.comments,
            x.created.label("last"),
            windows.c.samples,
            start.c.value.label("initial"),
            start.c.created.label("first"),
            start.c.comments.label("first_comments"),
            ob.title,
            sc.name,
            raw.event,
            d.events.c.tags,
            d.topics.c.id.label("topic"),
        )
        .select_from(
            windows.join(a, x.id == windows.c.id)
            .join(start, start.c.id == windows.c.start)
            .join(d.observations, ob.id == x.observation)
            .join(d.sources, sc.id == ob.source)
            .join(d.raw, raw.id == ob.item)
            .join(d.events, d.events.c.id == raw.event)
            .outerjoin(d.topics, d.topics.c.event == raw.event)
        )
        .where(windows.c.rn == 1)
    )
    for r in c.execute(q).mappings():
        change = r["value"] - r["initial"] if r["first"] < r["last"] else None
        direction = "单次" if change is None else "增加" if change > 0 else "减少" if change < 0 else "持平"
        yield dict(
            r,
            delta=change,
            direction=direction,
            metric=METRICS[r["kind"]],
            until=int(datetime.fromisoformat(bounds[1]).timestamp()),
        )


def overview(c, kind="github", days=7, direction="", industry="", q="", page=1, clock=None):
    bounds = period(days, clock)
    word = q.strip().casefold()
    result = [
        v
        for v in summary(c, bounds, kind)
        if (not industry or industry in (v["tags"] or []))
        and (not word or word in v["title"].casefold() or word in v["name"].casefold())
    ]
    stats = Counter(v["direction"] for v in result)
    if direction:
        result = [v for v in result if v["direction"] == direction]
    # Put changes above levels and never compare scores between platforms.
    result.sort(
        key=lambda v: (v["delta"] is not None, abs(v["delta"] or 0), v["value"], v["last"], v["id"]),
        reverse=True,
    )
    total = len(result)
    pages = max(1, (total + SIZE - 1) // SIZE)
    page = max(1, min(page, pages))
    return dict(
        start=bounds[0],
        end=bounds[1],
        kind=kind,
        days=days,
        metric=METRICS[kind],
        stats={k: stats[k] for k in DIRECTIONS},
        page=page,
        pages=pages,
        total=total,
        items=result[(page - 1) * SIZE : page * SIZE],
    )


def history(c, identifier, days=7, page=1, as_of=None):
    """Pin the end to the selected reading, even when the next collection has already completed."""
    point = d.one(c, d.activity_samples, id=identifier)
    if not point:
        return None
    a = d.activity_samples.c
    b = d.batches.c
    sc = d.source_checks.c
    bounds = period(days, as_of.astimezone(d.TZ) if as_of and as_of.tzinfo else None)
    if not bounds[0] <= point["created"] <= bounds[1] or bounds[1] > d.now():
        return None
    where = sa.and_(
        a.observation == point["observation"],
        a.kind == point["kind"],
        a.target == point["target"],
        a.created.between(*bounds),
        sa.or_(a.created < point["created"], sa.and_(a.created == point["created"], a.id <= identifier)),
    )
    count = c.scalar(sa.select(sa.func.count()).select_from(d.activity_samples).where(where))
    pages = max(1, (count + DETAIL - 1) // DETAIL)
    page = max(1, min(page, pages))
    stmt = (
        sa.select(a.id, a.created, a.value, a.breakdown, a.comments, b.id.label("batch"))
        .select_from(
            d.activity_samples.join(d.source_checks, sc.id == a.check_id).outerjoin(
                d.batches, b.batch == sc.batch
            )
        )
        .where(where)
        .order_by(a.created.desc(), a.id.desc())
        .offset((page - 1) * DETAIL)
        .limit(DETAIL)
    )
    items = [dict(v) for v in c.execute(stmt).mappings()]
    ref = d.one(c, d.observations, id=point["observation"])
    topic = d.one(c, d.topics, event=d.one(c, d.raw, id=ref["item"])["event"])
    return dict(
        url=point["url"],
        title=ref["title"],
        kind=point["kind"],
        metric=METRICS[point["kind"]],
        topic=topic and topic["id"],
        target=point["target"],
        until=int(datetime.fromisoformat(bounds[1]).timestamp()),
        start=bounds[0],
        end=bounds[1],
        items=items,
        total=count,
        page=page,
        pages=pages,
    )
