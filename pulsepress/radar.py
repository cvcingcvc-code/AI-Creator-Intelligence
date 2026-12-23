"""Database-side filters across the complete collection, including bilingual observations."""

from datetime import datetime, timedelta

import sqlalchemy as sa

import db as d


def stats(c):
    e = d.events.c
    main = e.tags[0].as_string()
    first_day = (datetime.now(d.TZ) - timedelta(days=6)).date().isoformat()
    day = sa.func.substr(e.created, 1, 10)
    industries = {k or "未分类": n for k, n in c.execute(sa.select(main, sa.func.count()).group_by(main))}
    days = dict(c.execute(sa.select(day, sa.func.count()).where(e.created >= first_day).group_by(day)).all())
    return dict(industries=industries, days=days, total=sum(industries.values()))


def matches(c, q="", industry="", category="", source=0, days=0, evidence="", order="时间", page=1, angle=""):
    e, o, t = d.events.c, d.observations.c, d.topics.c
    analysis = e.analysis
    filters = [t.id.is_not(None)]
    if industry:
        tags = (
            sa.func.json_each(e.tags)
            if c.dialect.name == "sqlite"
            else sa.func.json_array_elements_text(e.tags)
        ).table_valued("value")
        filters.append(sa.exists(sa.select(1).select_from(tags).where(tags.c.value == industry)))
    if category:
        filters.append(analysis["category"].as_string() == category)
    if days:
        since = (datetime.now(d.TZ).date() - timedelta(days=days - 1)).isoformat()
        filters.extend([analysis["time"].as_string() >= since, analysis["time"].as_string() <= d.now()])
    if angle:
        filters.append(t.stage != "已创作")
        if angle == "多个角度":
            filters.append(analysis["angle_count"].as_integer() >= 2)
        elif angle == "已手选":
            filters.append(analysis["angle_choice"]["id"].as_integer().is_not(None))
        elif angle == "需重选":
            filters.append(analysis["angle_expired"].as_boolean().is_(True))
    if evidence == "有互动":
        filters.append(analysis["attention"].as_string() != "数据不足")
    elif evidence == "有原始出处":
        filters.append(analysis["coverage"]["primary"][0].as_string().is_not(None))
    elif evidence == "多方报道":
        filters.append(analysis["coverage"]["owners"][1].as_string().is_not(None))
    elif evidence == "型号对读":
        filters.append(analysis["model_peers"][0]["event"].as_integer().is_not(None))
    elif evidence == "双语待核":
        filters.append(analysis["edition_review"].as_boolean().is_(True))
    elif evidence == "中英对照":
        filters.append(analysis["bilingual"].as_boolean().is_(True))
    elif evidence == "仅线索":
        filters.append(analysis["coverage"]["owners"][0].as_string().is_(None))
    elif evidence == "多条记录":
        filters.append(analysis["coverage"]["observations"].as_integer() >= 2)
    text = q.strip().casefold()
    for prefix in ("https://doi.org/", "https://dx.doi.org/", "http://doi.org/", "doi:", "doi："):
        if text.startswith(prefix) and text[len(prefix) :].lstrip().startswith("10."):
            text = text[len(prefix) :].strip()
            break
    if text or source:
        where = []
        if source:
            where.append(o.source == source)
        if text:
            where.append(
                sa.or_(
                    *(
                        sa.func.lower(col).contains(text, autoescape=True)
                        for col in (
                            o.title,
                            o.summary,
                            o.owner,
                            o.details["listed_source"].as_string(),
                            o.details["title_zh"].as_string(),
                            o.details["parallel"]["title"].as_string(),
                            o.details["parallel_warning"]["title"].as_string(),
                            o.details["byline"].as_string(),
                            o.details["doi"].as_string(),
                            d.sources.c.name,
                            analysis["field"].as_string(),
                            analysis["technology"].as_string(),
                            t.angle,
                        )
                    )
                )
            )
        sub = (
            sa.select(1)
            .select_from(
                d.observations.join(d.raw, d.raw.c.id == o.item).join(d.sources, d.sources.c.id == o.source)
            )
            .where(d.raw.c.event == e.id, *where)
            .correlate(d.events, d.topics)
        )
        filters.append(sa.exists(sub))
    tables = d.events.join(d.topics, t.event == e.id)
    total = c.scalar(sa.select(sa.func.count()).select_from(tables).where(*filters))
    limit = 20
    pages = max(1, (total + limit - 1) // limit)
    page = max(1, min(page, pages))
    order_by = {"评分": t.score, "入库": e.created}.get(
        order, sa.func.coalesce(analysis["time"].as_string(), "")
    )
    query = (
        sa.select(e.id, e.title, e.created, e.tags, e.analysis, t.id.label("topic"), t.score, t.stage)
        .select_from(tables)
        .where(*filters)
        .order_by(order_by.desc(), e.id.desc())
        .limit(limit)
        .offset((page - 1) * limit)
    )
    results = [dict(r) for r in c.execute(query).mappings()]
    summaries = {}
    if results:
        urls = [r["analysis"].get("origin") for r in results]
        editions = [
            r["analysis"]["edition_observation"] for r in results if r["analysis"].get("edition_observation")
        ]
        for row in c.execute(
            sa.select(o.id, o.url, o.summary, o.details, o.source, o.title)
            .where(sa.or_(o.url.in_(urls), o.id.in_(editions)))
            .order_by(o.id)
        ).mappings():
            summaries[row["id"]] = row
            summaries.setdefault(row["url"], row)
    for item in results:
        info = item.pop("analysis")
        original = summaries.get(info.get("observation") or info.get("origin"), {})
        detail = original.get("details") or {}
        notice = summaries.get(info.get("edition_observation"), original)
        pair = notice.get("details") or {}
        item.update(
            summary=original.get("summary", ""),
            listed=detail.get("listed_source"),
            title_zh=detail.get("title_zh"),
            parallel=pair.get("parallel"),
            parallel_warning=pair.get("parallel_warning"),
            notice=dict(title=notice["title"], url=notice["url"])
            if notice and notice is not original
            else None,
            **{
                k: info.get(k)
                for k in (
                    "origin",
                    "source",
                    "time",
                    "time_label",
                    "attention",
                    "attribution",
                    "coverage",
                    "category",
                    "model_peers",
                    "angle_count",
                    "angle_choice",
                    "angle_expired",
                )
            },
        )
    return dict(items=results, total=total, pages=pages, page=page)
