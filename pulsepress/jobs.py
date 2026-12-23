"""A single durable worker. Idempotent stages resume after the last checkpoint."""

from datetime import datetime, timedelta
from threading import Event, Lock, Thread
from time import monotonic

from apscheduler.schedulers.background import BackgroundScheduler

import backup
import collection_history as batches
import collector
import db as d
import editorial as ed
import optimizer
import semantics
import visuals
from draft_history import Conflict

PLANS = {
    "今日工作流": ["采集", "分析", "研究", "创作", "配图", "审核", "整理"],
    "全网检索": ["采集", "分析"],
    "语义索引": ["语义索引"],
    "来源复测": ["来源复测", "分析"],
    batches.INITIAL: [batches.INITIAL, "分析"],
    batches.RECOVERY: [batches.RECOVERY, "分析"],
    "分析": ["分析"],
    "研究": ["分析", "研究"],
    "创作": ["创作"],
    "配图": ["配图"],
    "批量审核": ["审核"],
    "图文审核": ["配图", "审核"],
    "备份": ["备份"],
    "整理": ["整理"],
    "复盘": ["复盘"],
    "指定研究": ["指定研究"],
    "指定创作": ["指定创作", "指定配图", "指定审核"],
}
DAILY = ["分析", "研究", "创作", "图文审核", "整理", "复盘"]
scheduler = BackgroundScheduler(timezone=d.TZ)
queue_lock = Lock()
stop = Event()
worker = None
active = ("排队中", "执行中")


def enqueue(kind, params=None, slot=None):
    if kind not in PLANS:
        raise ValueError("未知任务")
    with queue_lock, d.engine.begin() as c:
        if slot and d.one(c, d.runs, slot=slot):
            return None
        for r in d.rows(c, d.runs, d.runs.c.status.in_(active)):
            if r["kind"] == kind and r["params"] == (params or {}):
                return r["id"]
            if kind == r["kind"] == "语义索引":
                raise Conflict("上一批索引仍在运行，请先等它结束或取消该批次")
        return d.add(
            c,
            d.runs,
            kind=kind,
            params=params or {},
            slot=slot,
            status=active[0],
            step=0,
            attempts=0,
            log=[],
            updated=d.now(),
            cancel=False,
        )


def schedule(cfg, clock):
    if cfg["mode"] == "手动" or cfg["paused"]:
        return []
    tasks = []
    for day in [clock.date(), clock.date() + timedelta(days=1)]:
        start = datetime.combine(day, datetime.min.time(), tzinfo=d.TZ)
        # Anchor intervals across midnight, including those that do not divide a day.
        first = (-((day - datetime(2020, 1, 1).date()).days * 1440)) % cfg["interval"]
        for m in range(first, 1440, cfg["interval"]):
            tasks.append(
                (start + timedelta(minutes=m), "今日工作流" if cfg["mode"] == "持续" else "全网检索")
            )
        if d.engine.dialect.name == "sqlite":
            tasks.append((start + timedelta(hours=3, minutes=15), "备份"))
        for name, hhmm in zip(DAILY, cfg["times"], strict=True):
            tasks.append((datetime.fromisoformat(f"{day}T{hhmm}").replace(tzinfo=d.TZ), name))
    return sorted(tasks, key=lambda x: x[0])


def tick(clock=None):
    clock = (clock or datetime.now(d.TZ)).replace(second=0, microsecond=0)
    with d.engine.connect() as c:
        cfg = d.config(c)
    for t, k in schedule(cfg, clock):
        if t == clock:
            enqueue(k, slot=f"{k}-{t.isoformat()}")


def selected():
    with d.engine.connect() as c:
        limits = d.config(c)["limits"]
        return ed.ranked(c)[: limits[1]], limits


def produce():
    ranked, limits = selected()
    result = []
    for t in ranked:
        checkpoint()
        if len(result) >= limits[2]:
            break
        with d.engine.connect() as c:
            if d.one(c, d.articles, topic=t["id"]):
                continue
            card = d.one(c, d.cards, topic=t["id"])
            if c.scalar(
                d.sa.select(d.articles.c.id)
                .join(d.cards, d.cards.c.topic == d.articles.c.topic)
                .where(d.cards.c.concept == card["concept"])
            ):
                continue
            used = [
                c.scalar(
                    d.sa.select(d.sa.func.count())
                    .select_from(d.articles)
                    .where(d.articles.c.created.startswith(d.now()[:10]), d.articles.c.platform == p)
                )
                for p in ("微信", "小红书")
            ]
        if sum(used) >= limits[2]:
            break
        if used[0] < limits[3]:
            platform = "微信"
        elif used[1] < limits[4]:
            platform = "小红书"
        else:
            break
        result.append(ed.write(t["id"], platform))
    return f"新增 {len(result)} 份草稿，保留已有版本"


def stage(name, p):
    if name == "语义索引":
        return semantics.build(p, current_id, checkpoint)
    if name == "采集":
        return collector.collect(checkpoint=checkpoint, job=current_id)
    if name == "来源复测":
        return collector.collect(source_id=p["source"], force=True, checkpoint=checkpoint, job=current_id)
    if name in (batches.INITIAL, batches.RECOVERY):
        return collector.collect(
            scope=name, source_ids=p["sources"], force=True, checkpoint=checkpoint, job=current_id
        )
    if name == "分析":
        return ed.analyze()
    if name == "研究":
        ranked, _ = selected()
        result = []
        for t in ranked:
            checkpoint()
            result.append(ed.research(t["id"]))
        return "；".join(result) or "暂无达标选题"
    if name == "创作":
        return produce()
    if name == "指定研究":
        return ed.research(p["topic"])
    if name == "指定创作":
        p["article"] = ed.write(p["topic"], p["platform"])
        return f"已保存 #{p['article']}"
    if name == "指定配图":
        return visuals.generate(p["article"])
    if name == "指定审核":
        return ed.review(p["article"])
    if name == "备份":
        return "备份已校验 · " + backup.snapshot().name
    if name == "复盘":
        with d.engine.begin() as c:
            result = optimizer.report(c)
            d.put(c, d.logs, dict(day=d.now()[:10]), result=result)
            return result["message"] + "；" + "；".join(result["advice"])
    with d.engine.connect() as c:
        pending = d.rows(c, d.articles, d.articles.c.state == "待审核")
    if name == "整理":
        return f"{len(pending)} 份待人工确认，未分发"
    fn = visuals.generate if name == "配图" else ed.review
    result = []
    for article in pending:
        checkpoint()
        result.append(fn(article["id"]))
    return "；".join(result) or "暂无待处理稿件"


class Cancelled(Exception):
    pass


current_id = None
deadline = 0


def checkpoint():
    if current_id is None:
        return
    if monotonic() > deadline:
        raise TimeoutError("步骤超时")
    with d.engine.connect() as c:
        if stop.is_set() or d.one(c, d.runs, id=current_id)["cancel"]:
            raise Cancelled()


def work():
    global current_id, deadline
    with d.engine.begin() as c:
        jobs = d.rows(c, d.runs, d.runs.c.status == active[0], d.runs.c.id, 1)
        if not jobs:
            return
        job = jobs[0]
        jid = job["id"]
        if (
            c.execute(
                d.runs.update()
                .where(d.runs.c.id == jid, d.runs.c.status == active[0])
                .values(status=active[1], updated=d.now())
            ).rowcount
            != 1
        ):
            return
    steps = PLANS[job["kind"]]
    record = job["log"]
    p = job["params"]
    for index in range(job["step"], len(steps)):
        with d.engine.begin() as c:
            if d.one(c, d.runs, id=jid)["cancel"]:
                d.edit(c, d.runs, jid, status="已取消", updated=d.now())
                return
        step = steps[index]
        start = monotonic()
        try:
            current_id = jid
            deadline = start + 300
            message = stage(step, p)
            checkpoint()
            if monotonic() - start > 300:
                raise TimeoutError("步骤超时")
            record.append(f"{d.now()[11:19]} · {step} · {message}")
            with d.engine.begin() as c:
                d.edit(
                    c,
                    d.runs,
                    jid,
                    step=index + 1,
                    params=p,
                    log=record,
                    updated=d.now(),
                    error=None,
                    status="完成" if index + 1 == len(steps) else active[1],
                )
        except Cancelled:
            with d.engine.begin() as c:
                d.edit(c, d.runs, jid, status=active[0] if stop.is_set() else "已取消", updated=d.now())
            return
        except Exception as ex:
            msg = (
                step
                + " · "
                + (
                    str(ex)[:140]
                    if isinstance(ex, (ValueError, RuntimeError, TimeoutError))
                    else type(ex).__name__
                )
            )
            record.append(f"{d.now()[11:19]} · 失败 · {msg}")
            with d.engine.begin() as c:
                d.edit(
                    c,
                    d.runs,
                    jid,
                    status="失败" if job["attempts"] >= 2 or isinstance(ex, ValueError) else active[0],
                    attempts=job["attempts"] + 1,
                    error=msg,
                    log=record,
                    updated=d.now(),
                )
            return

        finally:
            current_id = None


def loop():
    import logging

    while not stop.wait(0.6):
        try:
            work()
        except Exception:
            logging.exception("队列执行异常")


def shutdown():
    stop.set()
    scheduler.shutdown()
    if worker:
        worker.join(timeout=60)


def start():
    global worker
    stop.clear()
    with d.engine.begin() as c:
        c.execute(d.runs.update().where(d.runs.c.status == active[1]).values(status=active[0]))
        # A crash during an external write is ambiguous. Never repeat the send on restart.
        c.execute(
            d.distribution.update()
            .where(d.distribution.c.channel == "微信草稿", d.distribution.c.status == "上传中")
            .values(status="结果待核实", error="上传期间服务中断，请先到官方后台核对", updated=d.now())
        )
    scheduler.add_job(tick, "interval", seconds=20, next_run_time=datetime.now(d.TZ), coalesce=True)
    scheduler.start()
    worker = Thread(target=loop, daemon=True)
    worker.start()
