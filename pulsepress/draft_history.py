"""Versioned text, gallery parameters, original image references and optimistic editing locks."""

import re

import db as d

FIELDS = {"title": "标题", "intro": "摘要", "body": "正文", "tags": "标签", "comment": "首评"}
VISUAL_FIELDS = {
    "heading": "图上标题",
    "content": "图片文字",
    "accent": "配色",
    "template": "版式",
    "position": "顺序",
    "_background": "插画",
    "theme": "主题",
    "motif": "图标",
}
CLASSIC = {"theme": "经典", "motif": "材料"}
MODES = ("图文", "文字", "配图")


class Conflict(ValueError):
    """No external action or write should be made using a stale editor."""


def available(c, aid):
    if d.one(c, d.distribution, article=aid, status="上传中"):
        raise Conflict("微信草稿正在提交，请等待提交结果再修改")


def acquire(c, aid, rev):
    """Serialize edits and submissions in the database, before mutating any related table."""
    table = d.articles
    updated = c.execute(
        table.update()
        .where(table.c.id == aid, table.c.rev == rev, table.c.state != "已发布")
        .values(rev=table.c.rev)
    )
    if updated.rowcount != 1:
        raise Conflict("版本已改变或稿件已发布，请保留输入并重新打开")
    available(c, aid)
    return d.one(c, table, id=aid)


def collect(c, aid):
    images = d.rows(c, d.assets, d.assets.c.article == aid, d.assets.c.position)
    if not images:
        return []
    bg = {
        row["asset"]: row["filename"]
        for row in d.rows(c, d.backgrounds, d.backgrounds.c.asset.in_([v["id"] for v in images]))
    }
    styles = {
        row["asset"]: {k: row[k] for k in CLASSIC}
        for row in d.rows(c, d.visual_styles, d.visual_styles.c.asset.in_([v["id"] for v in images]))
    }
    return [
        v | {"_background": bg.get(v["id"]), "_total": len(images)} | styles.get(v["id"], CLASSIC)
        for v in images
    ]


def frame(c, aid, rev):
    return d.one(c, d.editions, article=aid, rev=rev) if rev else None


def book(c, a):
    """Read a coherent saved view. Never bind a historical article to current pictures."""
    view = frame(c, a["id"], a["rev"])
    if view:
        return view
    active = d.one(c, d.articles, id=a["id"])
    if active and active["rev"] == a["rev"]:
        return {"assets": collect(c, a["id"]), "watermark": d.config(c)["watermark"]}
    return {"assets": [], "watermark": None}


def capture(c, article, purpose, source_rev=None, watermark=None):
    aid, rev = article["id"], article["rev"]
    if watermark is None:
        earlier = frame(c, aid, rev - 1)
        watermark = earlier["watermark"] if earlier else d.config(c)["watermark"]
    d.add(
        c,
        d.editions,
        article=aid,
        rev=rev,
        assets=collect(c, aid),
        purpose=purpose,
        source_rev=source_rev,
        watermark=watermark,
    )


def attach_initial(c, article):
    # Generation is intentionally a queue step after the text. A crash between them is recoverable.
    view = frame(c, article["id"], article["rev"])
    if not view:
        capture(c, article, "首次生成配图")
    elif not view["assets"]:
        d.edit(c, d.editions, view["id"], assets=collect(c, article["id"]))
    else:
        raise Conflict("本版已有图片记录，未替换")


def public(v):
    return (
        CLASSIC
        | {k: value for k, value in v.items() if not k.startswith("_")}
        | dict(illustrated=bool(v.get("_background")))
    )


def versions(c, aid, before=None, limit=50):
    t = d.versions
    condition = t.c.article == aid
    if before:
        condition &= t.c.rev < before
    rows = d.rows(c, t, condition, t.c.rev.desc(), limit)
    if not rows:
        return []
    m = d.editions
    pictures = {
        r["rev"]: r for r in d.rows(c, m, (m.c.article == aid) & m.c.rev.in_([r["rev"] for r in rows]))
    }
    for row in rows:
        info = pictures.get(row["rev"])
        row.update(
            purpose=info["purpose"] if info else "历史文字",
            images=len(info["assets"]) if info else None,
            source_rev=info["source_rev"] if info else None,
        )
    return rows


def lookup(c, aid, target):
    past = d.one(c, d.versions, article=aid, rev=target)
    if not past:
        raise ValueError("历史版本不存在")
    return past["snapshot"], frame(c, aid, target)


def image(c, aid, rev, vid):
    article, view = lookup(c, aid, rev)
    matches = [v for v in view["assets"] if v["article"] == aid and v["id"] == vid] if view else []
    if len(matches) != 1:
        raise ValueError("该版本没有这张配图")
    return matches[0], article["platform"], view["watermark"]


def compare(c, a, target):
    from writing import revisions

    old, view = lookup(c, a["id"], target)
    changes = []
    for field, label in FIELDS.items():
        current, past = a.get(field) or "", old.get(field) or ""
        if current == past:
            continue
        chunks = (
            revisions.delta(current, past)
            if max(len(current), len(past)) <= 5000
            else [dict(kind="delete", text=current), dict(kind="insert", text=past)]
        )
        changes.append(dict(field=field, label=label, parts=chunks))
    active = book(c, a)
    latest = {v["id"]: v for v in active["assets"]}
    images = []
    for v in view["assets"] if view else []:
        now = latest.get(v["id"]) or {}
        changed = [
            label
            for key, label in VISUAL_FIELDS.items()
            if now.get(key, CLASSIC.get(key)) != v.get(key, CLASSIC.get(key))
        ]
        images.append(public(v) | dict(changes=changed))
    mark_change = bool(view and view["watermark"] != active["watermark"])
    compatible = bool(images and set(latest) == {v["id"] for v in images})
    different = compatible and (mark_change or any(v["changes"] for v in images))
    choices = []
    if target < a["rev"] and a["state"] != "已发布":
        if changes and different:
            choices.append("图文")
        if changes:
            choices.append("文字")
        if different:
            choices.append("配图")
    return dict(
        target=target,
        rev=a["rev"],
        text=changes,
        assets=images,
        compatible=compatible,
        choices=choices,
        archived=bool(view),
        watermark=view["watermark"] if view else None,
        mark_changed=mark_change,
        previous={k: old.get(k) for k in FIELDS},
    )


def background_file(name):
    if not name:
        return None
    if not re.fullmatch(r"[0-9a-f]{32}\.png", name):
        raise ValueError("历史插画路径无效")
    path = d.DATA / name
    if path.is_symlink() or not path.is_file():
        raise ValueError("本版插画文件缺失，请从完整备份恢复")
    return path


def restore(c, aid, rev, target, mode):
    """Make a new version. Never delete an old version, rewrite an original file or restore approval."""
    import editorial

    article = acquire(c, aid, rev)
    changes = compare(c, article, target)
    if mode not in changes["choices"]:
        raise ValueError("所选历史版本没有可恢复的对应修改")
    past, view = lookup(c, aid, target)
    text = {k: past[k] for k in FIELDS} if mode in ("图文", "文字") else {}
    watermark = None
    if mode in ("图文", "配图"):
        watermark = view["watermark"]
        for v in view["assets"]:
            if v["article"] != aid:
                raise ValueError("图片归属不匹配")
            name = v.get("_background")
            background_file(name)
            d.edit(
                c,
                d.assets,
                v["id"],
                **{k: v[k] for k in VISUAL_FIELDS if not k.startswith("_") and k not in CLASSIC},
                updated=d.now(),
            )
            d.put(
                c,
                d.visual_styles,
                dict(asset=v["id"]),
                **{k: v.get(k, default) for k, default in CLASSIC.items()},
            )
            if name or d.one(c, d.backgrounds, asset=v["id"]):
                d.put(c, d.backgrounds, dict(asset=v["id"]), filename=name)
    return editorial.save(c, aid, purpose="恢复" + mode, source_rev=target, watermark=watermark, **text)
