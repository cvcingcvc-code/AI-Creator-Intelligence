import base64
import os
import re
import secrets
import sys
import threading
import webbrowser
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, model_validator

import activity
import angles
import archive
import collection_history as batches
import collector
import db as d
import draft_history as history
import editorial as ed
import evidence
import exports
import jobs
import models
import monitor
import optimizer
import providers
import radar
import scoring
import semantics
import source_access
import style_api
import verification
import visuals
import wechat
from writing import changes, exercise, preferences, production, revisions, select


@asynccontextmanager
async def lifespan(app):
    with (d.DATA / "worker.lock").open("a+b") as lock:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        d.init()
        jobs.start()
        yield
        jobs.shutdown()


app = FastAPI(title="北辰智能内容引擎", lifespan=lifespan)
app.include_router(style_api.router)
app.mount("/static", StaticFiles(directory=d.ROOT / "static"), name="static")


@app.middleware("http")
async def protect(request: Request, call_next):
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    pwd = os.getenv("PULSE_PASSWORD")
    if not pwd and host.split(":")[0] not in ("localhost", "127.0.0.1", "testserver"):
        return Response("Use localhost or configure PULSE_PASSWORD", 403)
    if pwd:

        def authorized(username, password):
            value = b"Basic " + base64.b64encode((username + ":" + password).encode())
            return password and secrets.compare_digest(
                request.headers.get("authorization", "").encode(), value
            )

        if authorized("viewer", os.getenv("PULSE_VIEWER_PASSWORD", "")):
            if request.method not in ("GET", "HEAD"):
                return Response(status_code=403)
        elif not authorized("admin", pwd):
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="PulsePress"'})
    if request.method not in ("GET", "HEAD") and (
        (origin and urlsplit(origin).netloc != host) or request.headers.get("X-Pulse") != "1"
    ):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers.update(
        {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        }
    )
    return response


@app.exception_handler(history.Conflict)
async def conflict(request, err):
    return JSONResponse({"detail": str(err)}, 409)


@app.exception_handler(ValueError)
async def invalid(request, err):
    return JSONResponse({"detail": str(err)[:180]}, 400)


@app.get("/")
def home():
    return FileResponse(d.ROOT / "static/index.html")


def require(c, table, key):
    row = d.one(c, table, id=key)
    if not row:
        raise HTTPException(404, "记录不存在")
    return row


@app.get("/api/schedule")
def schedule_state():
    with d.engine.connect() as c:
        return jobs.overview(c, d.config(c), datetime.now(d.TZ))


@app.get("/api/state")
def state(compact: bool = False):
    with d.engine.connect() as c:
        cfg = d.config(c)
        clock = datetime.now(d.TZ)
        next_run = next(
            (f"{t:%m-%d %H:%M} · {k}" for t, k in jobs.schedule(cfg, clock) if t > clock), "已暂停"
        )
        counts = {
            t.name: c.scalar(
                d.sa.select(d.sa.func.count()).select_from(t).where(t.c.created.startswith(d.now()[:10]))
            )
            for t in [d.raw, d.events, d.articles, d.assets]
        }
        data = {
            t.name: d.rows(c, t, order=t.c.id.desc(), limit=n)
            for t, n in [
                (d.industries, None),
                (d.keywords, None),
                (d.raw, 0 if compact else 600),
                (d.events, 600),
                (d.topics, 600),
                (d.articles, 300),
                (d.assets, 2100),
                (d.runs, 50),
                (d.notes, 200),
                (d.published, 300),
                (d.distribution, 200),
                (d.performance, 300),
                (d.feedback, 300),
                (d.usage, 300),
                (d.history, 10),
            ]
        }
        status = providers.status(c)
        ranked = ed.ranked(c)
        # Keep the candidate list navigable even when an older story gains attention.
        ids = {v["id"] for v in data["events"]}
        missing = {t["event"] for t in ranked} - ids
        if missing:
            data["events"].extend(d.rows(c, d.events, d.events.c.id.in_(missing)))
        if compact:
            for e in data["events"]:
                e["analysis"] = {
                    k: (e["analysis"] or {}).get(k) for k in ("source", "reasoning", "attention")
                }
                e.pop("signature", None)
            data["articles"] = [
                {k: v[k] for k in ("id", "topic", "platform", "title", "state", "updated", "rev")}
                for v in data["articles"]
            ]
            for n in data["research_notes"]:
                n["evidence"] = [{k: n["evidence"][0][k] for k in ("name", "status")}]
                n.pop("findings", None)
        sources = monitor.metadata(c)
        profiles = preferences.profiles(c, size=30)["items"]
        return dict(
            **data,
            counts=counts,
            sources=sources,
            source_health=monitor.overview(sources),
            intelligence=radar.stats(c),
            profiles=profiles,
            wechat=wechat.configured(),
            report=optimizer.report(c),
            config=cfg,
            now=d.now(),
            next=next_run,
            scheduling=jobs.overview(c, cfg, clock),
            ranked=ranked,
            models={r["role"]: r["ready"] for r in status["roles"]},
            model_status=status,
        )


@app.get("/api/radar")
def get_radar(
    q: str = Query("", max_length=200),
    industry: str = Query("", max_length=80),
    category: str = Query("", max_length=24),
    source: int = Query(0, ge=0),
    days: int = Query(0, ge=0, le=3650),
    evidence: str = Query("", max_length=20),
    angle: Literal["", "多个角度", "已手选", "需重选"] = "",
    order: Literal["时间", "评分", "入库"] = "时间",
    page: int = Query(1, ge=1),
):
    with d.engine.connect() as c:
        return radar.matches(c, q, industry, category, source, days, evidence, order, page, angle)


@app.get("/api/activity")
def activity_board(
    kind: Literal["github", "hn"] = "github",
    days: Literal["1", "7", "30"] = "7",
    direction: Literal["", "增加", "减少", "持平", "单次"] = "",
    industry: str = Query("", max_length=80),
    q: str = Query("", max_length=160),
    page: int = Query(1, ge=1),
):
    with d.engine.connect() as c:
        return activity.overview(c, kind, int(days), direction, industry, q, page)


@app.get("/api/activity/{identifier}")
def activity_history(
    identifier: int,
    days: Literal["1", "7", "30"] = "7",
    page: int = Query(1, ge=1),
    until: int = Query(0, ge=0, le=4102444800),
):
    end = datetime.fromtimestamp(until, d.TZ) if until else None
    with d.engine.connect() as c:
        result = activity.history(c, identifier, int(days), page, end)
        if not result:
            raise HTTPException(404, "所选时段没有这条互动记录，请刷新列表")
        return result


@app.get("/api/collections")
def collection_history(page: int = 1, scope: str = "全部"):
    with d.engine.connect() as c:
        return batches.history(c, page, scope)


@app.get("/api/collections/{identifier}")
def collection_detail(identifier: int):
    with d.engine.connect() as c:
        return batches.compare(c, identifier)


@app.get("/api/source-access")
def initial_access():
    with d.engine.connect() as c:
        return source_access.report(c)


@app.get("/api/source/{sid}/leads")
def related_leads(sid: int):
    with d.engine.connect() as c:
        return monitor.leads(c, require(c, d.sources, sid))


@app.get("/api/source/{sid}/checks")
def source_checks(sid: int):
    with d.engine.connect() as c:
        require(c, d.sources, sid)
        records = d.rows(c, d.source_checks, d.source_checks.c.source == sid, d.source_checks.c.id.desc(), 12)
        return [
            {k: v for k, v in r.items() if k != "details"}
            | {
                k: r["details"].get(k)
                for k in ("primary", "attempts", "retry_after", "route", "samples", "newest")
            }
            for r in records
        ]


@app.post("/api/source/{sid}/check")
def source_check(sid: int):
    with d.engine.connect() as c:
        src = require(c, d.sources, sid)
        if not src["enabled"] or src["kind"] == "search":
            raise ValueError("只能单独检测已启用的公开来源")
    return {"id": jobs.enqueue("来源复测", dict(source=sid)), "message": "已安排来源复测"}


@app.get("/api/topic/{tid}")
def get_topic(tid: int):
    with d.engine.connect() as c:
        t = require(c, d.topics, tid)
        event = require(c, d.events, t["event"])
        parent = d.one(c, d.topics, event=event["parent"]) if event["parent"] else None
        prior = (event["analysis"] or {}).get("previous_topic")
        related = []
        if prior:
            related = [
                {k: a[k] for k in ("id", "title", "state", "platform")}
                for a in d.rows(c, d.articles, d.articles.c.topic == prior)
            ]
        refs = evidence.references(c, t["event"])[t["event"]]
        card = d.one(c, d.cards, topic=tid)
        note = d.one(c, d.notes, topic=tid)
        fresh = angles.fresh(note, refs)
        change = None
        if fresh and card:
            original = note["evidence"][0]
            change = changes.detail(original, select(original, card["concept"]))
        return dict(
            activity=list(activity.summary(c, activity.period(30), event=t["event"])),
            change=change,
            angles=angles.inspect(c, tid, refs, card),
            related=related,
            topic=t,
            citations=refs,
            parent=parent,
            event=event,
            score=d.rows(c, d.scores, d.scores.c.topic == tid, d.scores.c.id.desc(), 1)[0],
            refs=d.rows(c, d.raw, d.raw.c.event == t["event"]),
            note=note,
            note_stale=bool(note and not fresh),
            card=card,
        )


@app.post("/api/topic/{tid}/angle")
def change_angle(tid: int, choice: angles.Choice):
    with jobs.queue_lock, d.engine.begin() as c:
        topic = require(c, d.topics, tid)
        if c.scalar(d.sa.select(d.runs.c.id).where(d.runs.c.status.in_(jobs.active)).limit(1)):
            raise history.Conflict("任务仍在进行，请等队列空闲后再选角度")
        refs = evidence.references(c, topic["event"])[topic["event"]]
        changed = angles.choose(c, tid, refs, d.one(c, d.cards, topic=tid), choice)
        if changed:
            scoring.score(c, only=tid)
            note = d.one(c, d.notes, topic=tid)
            if angles.fresh(note, refs) and isinstance(note.get("findings"), dict):
                card = d.one(c, d.cards, topic=tid)
                d.edit(c, d.notes, note["id"], findings=note["findings"] | {"编辑建议": card["sample"]})
        return {"changed": changed, "message": "已更新选题和评分" if changed else "当前角度未变"}


class Job(BaseModel):
    kind: str
    topic: int | None = None
    platform: Literal["微信", "小红书"] = "微信"


@app.post("/api/run")
def run(data: Job):
    params = {}
    if data.kind == "语义索引":
        raise ValueError("请在历史内容库查看索引范围并确认")
    if data.kind == "来源复测":
        raise ValueError("请选择要检测的信息源")
    if data.kind in (batches.INITIAL, batches.RECOVERY):
        with d.engine.connect() as c:
            sources = batches.group(c, data.kind)
            if not sources:
                raise ValueError("当前没有符合条件的公开订阅")
            params = dict(sources=sources)
    if data.kind.startswith("指定"):
        with d.engine.connect() as c:
            require(c, d.topics, data.topic)
        params = dict(topic=data.topic, platform=data.platform)
    return {"id": jobs.enqueue(data.kind, params)}


@app.post("/api/cancel/{jid}")
def cancel(jid: int):
    with d.engine.begin() as c:
        job = require(c, d.runs, jid)
        if job["status"] in jobs.active:
            d.edit(c, d.runs, jid, cancel=True)
        return {"message": "将在步骤结束时停止"}


class Draft(BaseModel):
    rev: int
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=50000)
    tags: str = Field(max_length=300)
    comment: str = Field(max_length=800)
    intro: str | None = Field(default=None, max_length=400)

    @model_validator(mode="after")
    def content(self):
        if not self.title.strip() or not self.body.strip():
            raise ValueError("标题和正文不可为空")
        return self


@app.get("/api/article/{aid}")
def article(aid: int):
    with d.engine.connect() as c:
        a = require(c, d.articles, aid)
        view = history.book(c, a)
        return dict(
            article=a,
            assets=[history.public(v) for v in view["assets"]],
            watermark=view["watermark"],
            versions=history.versions(c, aid),
            html=exports.html(c, a),
            note=production.sources(c, a),
            facts=verification.report(c, a),
            **production.summary(c, a),
        )


@app.post("/api/article/{aid}")
def update(aid: int, p: Draft):
    with d.engine.begin() as c:
        require(c, d.articles, aid)
        history.acquire(c, aid, p.rev)
        rev = ed.save(c, aid, **p.model_dump(exclude={"rev"}, exclude_none=True))
        return {"rev": rev}


@app.post("/api/article/{aid}/preview")
def preview(aid: int, p: Draft):
    with d.engine.connect() as c:
        a = require(c, d.articles, aid)
        if a["rev"] != p.rev:
            raise HTTPException(409, "稿件版本已变化，请先保留本地输入再重新打开")
        assets = history.book(c, a)["assets"]
        urls = {v["id"]: f"/api/article/{aid}/versions/{a['rev']}/image/{v['id']}.png" for v in assets}
        draft = a | p.model_dump(exclude_none=True, exclude={"rev"})
        return {"html": exports.html(c, draft, a["platform"] == "微信", urls), "saved": draft == a}


@app.get("/api/export/{aid}/{fmt}")
def export(aid: int, fmt: Literal["zip", "html"], rev: int | None = None):
    with d.engine.connect() as c:
        a = require(c, d.articles, aid)
        if rev is not None and rev != a["rev"]:
            raise HTTPException(409, "稿件已有更新，请重新打开后导出")
        headers = {"Content-Disposition": f'attachment; filename="PulsePress-{aid}.{fmt}"'}
        if fmt == "zip":
            return Response(exports.pack(c, a), media_type="application/zip", headers=headers)
        return HTMLResponse('<meta charset="utf-8">' + exports.html(c, a, True), headers=headers)


class Restore(BaseModel, extra="forbid"):
    rev: int = Field(ge=1)
    target: int = Field(ge=1)
    mode: Literal["图文", "文字", "配图"]


@app.get("/api/article/{aid}/versions")
def older(aid: int, before: int):
    with d.engine.connect() as c:
        require(c, d.articles, aid)
        return history.versions(c, aid, before)


@app.get("/api/article/{aid}/versions/{rev}")
def compare(aid: int, rev: int):
    with d.engine.connect() as c:
        return history.compare(c, require(c, d.articles, aid), rev)


@app.post("/api/article/{aid}/restore")
def restore(aid: int, data: Restore):
    with d.engine.begin() as c:
        rev = history.restore(c, aid, data.rev, data.target, data.mode)
        return {"message": f"已恢复为 v{rev}，请重新审核", "rev": rev}


class Mark(BaseModel, extra="forbid"):
    rev: int = Field(ge=1)
    watermark: str = Field(max_length=30, pattern=r"^[^\x00-\x1f\x7f]*$")


@app.post("/api/article/{aid}/watermark")
def mark_watermark(aid: int, data: Mark):
    with d.engine.begin() as c:
        a = history.acquire(c, aid, data.rev)
        current = history.book(c, a)
        if not current["assets"]:
            raise ValueError("请先生成配图")
        if current["watermark"] == data.watermark:
            return {"message": "本稿水印没有变化", "rev": data.rev}
        rev = ed.save(c, aid, purpose="修改水印", watermark=data.watermark)
        return {"message": "已更新本稿的全部图片", "rev": rev}


def picture(v, platform, watermark, fmt):
    return Response(
        visuals.render(v, platform, watermark, fmt),
        media_type="image/png" if fmt == "png" else "image/svg+xml",
    )


@app.get("/api/article/{aid}/versions/{rev}/image/{vid}.{fmt}")
def historic_image(aid: int, rev: int, vid: int, fmt: Literal["png", "svg"]):
    with d.engine.connect() as c:
        return picture(*history.image(c, aid, rev, vid), fmt)


def lookup_asset(c, vid, rev=None, *, editing=False):
    aid = require(c, d.assets, vid)["article"]
    a = history.acquire(c, aid, rev) if editing else require(c, d.articles, aid)
    if rev is not None and rev != a["rev"]:
        raise history.Conflict("图片版本已变化，请重新打开")
    view = history.book(c, a)
    image = next((v for v in view["assets"] if v["id"] == vid), None)
    if not image:
        raise ValueError("稿件版本中缺少这张图")
    return a, view, history.CLASSIC | {"_total": len(view["assets"])} | image


@app.get("/api/image/{vid}.{fmt}")
def image(vid: int, fmt: Literal["png", "svg"], rev: int | None = None):
    with d.engine.connect() as c:
        a, view, v = lookup_asset(c, vid, rev)
        return picture(v, a["platform"], view["watermark"], fmt)


@app.get("/api/image/{vid}")
def get_asset(vid: int):
    with d.engine.connect() as c:
        a, view, v = lookup_asset(c, vid)
        return dict(
            asset=history.public(v),
            themes={k: colors[3] for k, colors in visuals.THEMES.items()} | {"经典": "#137d84"},
            motifs=list(visuals.icons.MOTIFS),
            platform=a["platform"],
            rev=a["rev"],
            state=a["state"],
            watermark=view["watermark"],
            title=a["title"],
        )


class Visual(BaseModel, extra="forbid"):
    rev: int = Field(ge=1)
    heading: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=350)
    accent: str = Field(pattern="^#[0-9a-fA-F]{6}$")
    template: Literal["知识", "流程", "封面", "架构", "时间线", "对比"]
    remove_artwork: bool = False
    theme: str | None = Field(default=None, max_length=10)
    motif: str | None = Field(default=None, max_length=10)
    sync_theme: bool = False

    def apply(self, v):
        if any(
            not value.strip() or re.search(r"[\x00-\x09\x0b-\x1f\x7f]", value)
            for value in (self.heading, self.content)
        ):
            raise ValueError("图片文字不能为空或包含无效字符")
        parts = {"流程": 3, "时间线": 3, "架构": 3, "对比": 2}.get(self.template)
        if parts and (
            len(self.content.split("|")) != parts or not all(s.strip() for s in self.content.split("|"))
        ):
            raise ValueError(f"请用 | 分隔 {parts} 项内容")
        if (v["kind"] == "封面") != (self.template == "封面"):
            raise ValueError("请保留封面类型")
        if self.theme is not None and self.theme != "经典" and self.theme not in visuals.THEMES:
            raise ValueError("未知图片主题")
        if self.motif is not None and self.motif not in visuals.icons.MOTIFS:
            raise ValueError("未知主题图标")
        change = self.model_dump(include={"heading", "content", "template", "accent"})
        styles = self.model_dump(include={"theme", "motif"}, exclude_none=True)
        layer = {"_background": None} if self.remove_artwork else {}
        return v | change | styles | layer, change


@app.post("/api/image/{vid}/preview")
def image_preview(vid: int, data: Visual):
    with d.engine.connect() as c:
        a, view, v = lookup_asset(c, vid, data.rev)
        proposed, _ = data.apply(v)
        return picture(proposed, a["platform"], view["watermark"], "png")


@app.post("/api/image/{vid}")
def update_image(vid: int, data: Visual):
    with d.engine.begin() as c:
        a, view, v = lookup_asset(c, vid, data.rev, editing=True)
        proposed, change = data.apply(v)
        edits = []
        for asset in view["assets"]:
            current = history.CLASSIC | {"_total": len(view["assets"])} | asset
            if asset["id"] == vid:
                target = proposed
                fields = change
            elif data.sync_theme:
                target = current | dict(theme=proposed["theme"], accent=proposed["accent"])
                fields = {"accent": target["accent"]}
            else:
                continue
            if target == current:
                continue
            try:
                visuals.render(target, a["platform"], view["watermark"], "svg")
            except ValueError as err:
                raise ValueError(f"第 {asset['position'] + 1} 张图片 · {err}") from err
            edits.append((target, fields))
        if not edits:
            return {"message": "图片没有变化", "rev": a["rev"]}
        for target, fields in edits:
            d.edit(c, d.assets, target["id"], **fields, updated=d.now())
            d.put(c, d.visual_styles, dict(asset=target["id"]), theme=target["theme"], motif=target["motif"])
        if data.remove_artwork and v.get("_background"):
            d.put(c, d.backgrounds, dict(asset=vid), filename=None)
        rev = ed.save(c, a["id"], purpose="整套配色" if len(edits) > 1 else "修改" + v["kind"])
        return {"message": f"已更新 {len(edits)} 张配图", "rev": rev}


class CardOrder(BaseModel, extra="forbid"):
    rev: int = Field(ge=1)
    ids: list[int] = Field(min_length=2, max_length=8)


@app.post("/api/order/{aid}")
def reorder(aid: int, data: CardOrder):
    with d.engine.begin() as c:
        a = history.acquire(c, aid, data.rev)
        current = history.book(c, a)
        ids = [v["id"] for v in current["assets"]]
        if a["platform"] != "小红书" or sorted(data.ids) != sorted(ids):
            raise ValueError("卡片不匹配")
        if ids == data.ids:
            return {"message": "图片顺序没有变化", "rev": a["rev"]}
        for i, vid in enumerate(data.ids):
            d.edit(c, d.assets, vid, position=i, updated=d.now())
        rev = ed.save(c, aid, purpose="调整卡片顺序")
        return {"message": "顺序已保存", "rev": rev}


class FactDecision(BaseModel, extra="forbid"):
    rev: int = Field(ge=1)
    key: str = Field(min_length=1, max_length=80)
    outcome: Literal["已核对", "存疑"]
    reason: str = Field(min_length=1, max_length=400)
    link: str = Field(default="", max_length=1800)
    last: int = Field(default=0, ge=0)


@app.post("/api/article/{aid}/facts")
def mark_fact(aid: int, data: FactDecision):
    with d.engine.begin() as c:
        t = d.articles
        if (
            c.execute(
                t.update()
                .where(t.c.id == aid, t.c.rev == data.rev, t.c.state == "待审核")
                .values(updated=d.now())
            ).rowcount
            != 1
        ):
            raise HTTPException(409, "稿件已修改或不在待审核状态，请重新打开")
        article = require(c, t, aid)
        verification.record(c, article, data.key, data.outcome, data.reason, data.link, data.last)
        ed.recheck(c, aid)
        return {"message": "本版核对意见已记录，整篇仍需人工确认"}


class Decision(BaseModel):
    action: Literal["审核", "核验", "通过", "退回", "准备", "已发布"]
    rev: int
    text: str = Field(default="", max_length=500)


@app.post("/api/decision/{aid}")
def decide(aid: int, data: Decision):
    action = data.action
    if action == "审核":
        return {"message": ed.review(aid, automatic=False, expected=data.rev)}
    with d.engine.begin() as c:
        a = require(c, d.articles, aid)
        if a["state"] == "已发布" or a["rev"] != data.rev:
            raise ValueError("已发布或版本发生变化")
        state = a["state"]
        if (
            c.execute(
                d.articles.update()
                .where(d.articles.c.id == aid, d.articles.c.rev == data.rev, d.articles.c.state == state)
                .values(updated=d.now())
            ).rowcount
            != 1
        ):
            raise HTTPException(409, "状态已改变，请刷新")
        history.available(c, aid)
        a = require(c, d.articles, aid)
        if action == "核验":
            if state != "待审核":
                raise ValueError("请先退回待审核状态")
            verification.decision(c, a, "已核验", data.text)
            ed.recheck(c, aid)
        elif action == "退回":
            if state == "待手动发布":
                raise ValueError("请通过保存新版本重新审核")
            if not data.text.strip():
                raise ValueError("请填写原因")
            verification.decision(c, a, "退回", data.text)
            ed.recheck(c, aid)
            d.add(c, d.feedback, article=aid, reason=data.text)
            state = "待审核"
        elif action == "通过":
            if state != "待审核":
                raise ValueError("当前状态不允许再次确认")
            if a["fact_check"] != "已核验" or not a["review"]:
                raise ValueError("请先执行审核并人工核验来源")
            verification.require_resolved(c, a)
            state = "已确认"
        elif action == "准备":
            if state != "已确认":
                raise ValueError("先确认稿件，或检查是否已经准备")
            verification.require_resolved(c, a)
            d.add(
                c,
                d.distribution,
                article=aid,
                rev=a["rev"],
                channel="手动",
                status="待手动发布",
                updated=d.now(),
            )
            state = "待手动发布"
        elif action == "已发布":
            if state != "待手动发布":
                raise ValueError("请先准备分发")
            url = collector.public_url(data.text)
            hosts = (
                ["mp.weixin.qq.com"]
                if a["platform"] == "微信"
                else ["www.xiaohongshu.com", "xiaohongshu.com", "xhslink.com"]
            )
            if (
                urlsplit(url).hostname not in hosts
                or not urlsplit(url).path
                or d.one(c, d.published, url=url)
            ):
                raise ValueError("请输入未记录过的对应平台作品链接")
            d.add(c, d.published, article=aid, rev=a["rev"], url=url)
            d.put(
                c,
                d.distribution,
                dict(article=aid, rev=a["rev"], channel="手动"),
                status="手动回填",
                updated=d.now(),
            )
            state = "已发布"
        d.edit(c, d.articles, aid, state=state, updated=d.now())
        d.put(c, d.drafts, dict(article=aid), rev=a["rev"], status=state, updated=d.now())
    return {"message": "已更新 · " + state}


class ModelChoice(BaseModel, extra="forbid"):
    slot: Literal["primary", "alternate", "disabled"] = "primary"
    model: str = Field(default="", max_length=128)


@app.get("/api/models")
def model_status():
    with d.engine.connect() as c:
        return providers.status(c)


@app.post("/api/models/{role}/probe")
def check_model(role: str, choice: ModelChoice):
    return providers.probe(role, choice.slot, choice.model)


@app.post("/api/models/{role}/select")
def switch_model(role: str, choice: ModelChoice):
    with d.engine.begin() as c:
        providers.choose(c, role, choice.slot, choice.model)
    return {"message": "已更新角色配置。后续请求将使用新设置"}


@app.post("/api/models/{role}/trial")
def local_trial(role: Literal["TEXT", "REVIEW"]):
    ep = models.options(role)
    if not ep or not ep.local:
        raise ValueError("试用仅允许已启用的本地文本或审核角色")
    prompt = (
        "用两句话解释智能助手为什么要核对文件生效日期，可用商店退货期限举例。"
        if role == "TEXT"
        else "请指出这段测试句子缺少哪种证据，限两句话。测试句子为「这个助手可以让每个人的效率翻倍」。"
    )
    result = models.call(role, prompt, 180, expected=ep)
    if not result:
        raise ValueError("没有取得完整回复，请检查本机服务、Token 上限和调用记录")
    return {"body": result}


@app.post("/api/models/{role}/exercise")
def model_exercise(role: Literal["TEXT", "REVIEW"], sample: exercise.Case):
    return exercise.check(role, sample)


class Config(BaseModel):
    mode: Literal["半自动", "手动", "持续"]
    paused: bool
    interval: int = Field(ge=10, le=1440)
    catch_up: StrictBool = True
    backup_time: str = "03:15"
    times: list[str] = Field(min_length=6, max_length=6)
    limits: list[int] = Field(min_length=5, max_length=5)
    weights: list[int] = Field(min_length=8, max_length=8)
    minimum: int = Field(ge=0, le=100)
    language: Literal["全部", "中文", "外文"]
    region: Literal["全球", "国内", "海外"]
    watermark: str = Field(max_length=30, pattern=r"^[^\x00-\x1f\x7f]*$")
    prompt: str = Field(max_length=2000)
    writing_mode: Literal["自动", "开头润色", "全文改写", "本地专题"] = "自动"
    tokens: int = Field(ge=0, le=1000000)
    budget: float = Field(ge=0, le=10000)

    @model_validator(mode="after")
    def check(self):
        from datetime import time

        if any(time.fromisoformat(t).strftime("%H:%M") != t for t in [*self.times, self.backup_time]):
            raise ValueError("时间格式 HH:MM")
        if (
            sum(self.weights) != 100
            or min(self.weights) < 0
            or min(self.limits) < 0
            or max(self.limits) > 100
        ):
            raise ValueError("分值合计应为100，数量范围0至100")
        return self


@app.post("/api/config")
def configure(data: Config):
    with jobs.queue_lock, d.engine.begin() as c:
        old = d.config(c)
        cfg = data.model_dump()
        jobs.reset_schedule(c, old, cfg)
        d.add(c, d.history, value=old)
        d.put(c, d.settings, dict(name="config"), value=cfg)
    return {"message": "配置已保存"}


@app.post("/api/source/{sid}")
def toggle(sid: int):
    with d.engine.begin() as c:
        s = require(c, d.sources, sid)
        d.edit(c, d.sources, sid, enabled=not s["enabled"])
    return {"message": "订阅状态已更新"}


class Entry(BaseModel):
    kind: Literal["订阅源", "行业", "关键词", "企业", "模型", "黑名单"]
    word: str = Field(min_length=1, max_length=80)
    value: str = Field(default="", max_length=500)


@app.post("/api/entry")
def entry(p: Entry):
    with d.engine.begin() as c:
        if p.kind == "订阅源":
            try:
                url = collector.public_url(p.value, True)
            except OSError as e:
                raise ValueError("无法解析订阅源地址") from e
            if d.one(c, d.sources, url=url) or d.one(c, d.sources, name=p.word):
                raise ValueError("源名称或链接重复")
            d.add(
                c,
                d.sources,
                name=p.word,
                url=url,
                kind="custom",
                enabled=True,
                trust=7,
                status="未检测",
                count=0,
            )
        elif p.kind == "行业":
            if d.one(c, d.industries, name=p.word):
                raise ValueError("行业已存在")
            d.add(c, d.industries, name=p.word, terms=(p.value or p.word).split())
        else:
            row = d.one(c, d.keywords, kind=p.kind, word=p.word)
            if row:
                c.execute(d.keywords.delete().where(d.keywords.c.id == row["id"]))
            else:
                d.add(c, d.keywords, kind=p.kind, word=p.word)
    return {"message": "监测设置已更新"}


@app.get("/api/search")
def search(q: str = ""):
    with d.engine.connect() as c:
        return archive.find(c, archive.question(q), compact=False)["matches"]


@app.get("/api/library")
def library(q: str = "", platform: str = "全部", state: str = "全部", days: int = 0, page: int = 1):
    with d.engine.connect() as c:
        return archive.find(c, archive.question(q, platform, state, days), page)


@app.get("/api/semantic/status")
def semantic_state():
    with d.engine.connect() as c:
        return semantics.inventory(c)[0]


class IndexRequest(BaseModel, extra="forbid"):
    ticket: str = Field(pattern="^[a-f0-9]{64}$")
    allow_remote: StrictBool = False


@app.post("/api/semantic/index")
def request_index(p: IndexRequest):
    with d.engine.connect() as c:
        params = semantics.prepare_batch(c, p.ticket, p.allow_remote)
    return {"id": jobs.enqueue("语义索引", params), "message": "已安排向量索引"}


class SemanticRequest(BaseModel, extra="forbid"):
    q: str = Field(min_length=1, max_length=200)
    platform: str = "全部"
    state: str = "全部"
    days: int = Field(default=0, ge=0, le=3650)
    target: str = Field(default="", max_length=64)
    allow_remote: StrictBool = False
    enrich: StrictBool = True
    request_id: str = Field(default="", pattern=r"^[a-zA-Z0-9_-]{12,72}$")


@app.post("/api/semantic")
def semantic(p: SemanticRequest):
    info = archive.question(p.q, p.platform, p.state, p.days)
    return semantics.lookup(
        info, target=p.target, allow_remote=p.allow_remote, request_id=p.request_id, enrich=p.enrich
    )


@app.post("/api/background/{vid}")
def background(vid: int, rev: int):
    models.background(vid, rev)
    return {"message": "已叠加插画"}


@app.post("/api/rewrite")
def rewrite(p: revisions.Paragraph):
    return revisions.propose(p)


@app.post("/api/wechat/check")
def permissions():
    return wechat.check()


class Confirm(BaseModel):
    rev: int
    confirm: Literal["仅保存微信草稿"]


@app.post("/api/wechat/draft/{aid}")
def wx_draft(aid: int, p: Confirm):
    return wechat.submit(aid, p.rev)


@app.post("/api/performance/{aid}")
def metrics(aid: int, p: dict[str, int]):
    if (
        not p
        or set(p) - set("阅读 曝光 点赞 收藏 评论 分享 新增关注 人工评分".split())
        or min(p.values()) < 0
        or p.get("人工评分", 0) > 5
    ):
        raise ValueError("请输入真实非负数据，评分 0 至 5")
    with d.engine.begin() as c:
        if not d.one(c, d.published, article=aid):
            raise ValueError("请先回填发布记录")
        d.add(c, d.performance, article=aid, metrics=p)
        if "人工评分" in p:
            d.add(c, d.feedback, article=aid, rating=p["人工评分"])
    return {"message": "已记录运营数据"}


if __name__ == "__main__":
    port = int(os.getenv("PULSE_PORT", "8765"))
    if "--open" in sys.argv:
        threading.Timer(2, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    # Avoid writing search terms and draft identifiers to process logs.
    uvicorn.run(
        app, host="0.0.0.0" if os.getenv("PULSE_PASSWORD") else "127.0.0.1", port=port, access_log=False
    )
