"""Bounded public collection with per-channel diagnostics, validators and provenance."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from threading import BoundedSemaphore, Lock
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

import activity
import channels
import collection_history as batches
import db as d
from catalog import CATALOG, describe
from catalog import PROJECTS as PROJECTS
from channels import clean
from correlate import digest
from ingest import Store, backfill
from ingest import classify as classify
from monitor import latest
from webread import TLS, Reader, ReadError
from webread import get_bytes as get_bytes
from webread import public_url as public_url

CATEGORIES = {
    "大语言模型": "llm gpt gemini claude llama transformers model 模型",
    "AI Agent": "agent mcp tool-use claude-code codex 智能体",
    "AI 编程": "codex claude\u00a0code python gemini\u00a0cli code 编程",
    "AI 搜索与 GEO": "search retrieval rag 搜索",
    "AI 自动化": "workflow automation dify langchain 自动化",
    "人工智能基础知识": "training reasoning attention tokenizer 推理",
    "开源项目": "github 开源 ollama",
    "GPU 与算力": "cuda gpu vllm nvidia 算力",
    "机器人与具身智能": "robot robotics 具身 机器人",
    "AI 硬件": "chip hardware 芯片 硬件",
    "AI 医疗": "medical health 医疗",
    "AI 教育": "education tutor 教育",
    "AI 金融": "finance bank 金融",
    "AI 工业制造": "manufacturing 工业 制造",
    "AI 文旅": "tourism travel 文旅",
    "AI 电商": "ecommerce shopping 电商",
    "AI 办公": "office copilot 办公",
    "AI 创业与商业化": "startup funding 融资",
    "AI 安全与隐私": "privacy security 安全 隐私",
    "AI 政策与行业变化": "policy regulation 政策 监管",
}

EXTRA = {
    "大语言模型": "qwen deepseek foundation~model chatgpt language~models mistral inference 大语言模型 文心 千问",
    "AI Agent": "agents agentic tool~use 多智能体 工具调用 agentscope browser~use",
    "AI 编程": "developer debug 软件开发 代码 编码 context~window testing programming",
    "AI 搜索与 GEO": "rerank vector database 向量 检索 引用 qdrant milvus weaviate llamaindex",
    "AI 自动化": "workflow pipeline mlflow 工作流 编排 自动化",
    "人工智能基础知识": "evaluation fine-tuning fine~tuning loss diffusion architecture pretraining 评测 训练 微调 量化",
    "开源项目": "open~source open-source open~weights pytorch",
    "GPU 与算力": "inference tensor kernel sglang accelerator 显存 加速 推理 计算 显卡",
    "机器人与具身智能": "humanoid embodied autonomy navigation 机械臂 人形 物理智能 自动驾驶",
    "AI 硬件": "accelerator device edge~ai wearable sensor 传感器 眼镜 端侧",
    "AI 医疗": "clinical medicine diagnostic healthcare patient 诊断 临床 药物",
    "AI 教育": "school education learning~assistant teach teacher 学校 老师 学生",
    "AI 金融": "financial fintech payment insurance 支付 保险 银行 财报",
    "AI 工业制造": "industrial factory production~line 工厂 产线",
    "AI 文旅": "hotel museum 旅游 文博 酒店",
    "AI 电商": "commerce retail 电商 零售 购物",
    "AI 办公": "assistant meeting excel slides ocr 会议 文档 表格",
    "AI 创业与商业化": "investment acquisition valuation 投资 并购 初创 收购 商业化",
    "AI 安全与隐私": "safety guardrails alignment responsible~ai 风险 防护 对齐",
    "AI 政策与行业变化": "regulatory law governance 治理 标准 法规 合规",
}


def seed(c):
    known = {s["url"] for s in d.rows(c, d.sources)}
    for spec in CATALOG.values():
        if spec.url not in known:
            d.add(
                c,
                d.sources,
                name=spec.name,
                url=spec.url,
                kind=spec.kind,
                trust=spec.trust,
                enabled=spec.enabled,
                status="未检测" if spec.enabled else "未配置",
                count=0,
            )
    for name, terms in CATEGORIES.items():
        words = list(dict.fromkeys((terms.replace("\u00a0", "~") + " " + EXTRA.get(name, "")).split()))
        row = d.one(c, d.industries, name=name)
        if not row:
            d.add(c, d.industries, name=name, terms=words)
        elif row["terms"] == terms.replace("\u00a0", "~").split():
            d.edit(c, d.industries, row["id"], terms=words)
    backfill(c)


def web_search(url):
    key = os.getenv("SEARCH_API_KEY")
    cap = int(os.getenv("SEARCH_DAILY_LIMIT") or 0)
    if os.getenv("PULSE_ENABLE_PAID") != "1" or not key or cap <= 0:
        raise ValueError("需显式启用搜索和限额")
    with d.engine.begin() as c:
        cfg = d.config(c)
        name = "search_daily"
        stored = d.one(c, d.settings, name=name)
        value = stored["value"] if stored else {}
        day = d.now()[:10]
        count = value.get(day, 0)
        if count >= cap:
            raise ValueError("搜索已达日限额")
        words = [k["word"] for k in d.rows(c, d.keywords) if k["kind"] != "黑名单"]
        d.put(c, d.settings, dict(name=name), value={day: count + 1})
    query = "AI " + (" OR ".join(words[:8]) if words else "artificial intelligence")
    params = {"q": query[:300], "freshness": "pw", "count": 15}
    if cfg["language"] != "全部":
        params["search_lang"] = "zh-hans" if cfg["language"] == "中文" else "en"
    result = httpx.get(url, params=params, headers={"X-Subscription-Token": key}, verify=TLS, timeout=12)
    result.raise_for_status()
    for row in result.json().get("web", {}).get("results", []):
        yield clean(row["title"]), row["url"], None, clean(row.get("description")), None


def primary_read(reader, spec, cache):
    """Allow one bounded retry of transient transport failures on the first document only."""
    options = {"metadata": cache}
    if spec.sample_bytes:
        options["prefix"] = spec.sample_bytes
    try:
        return reader.get(spec.url, **options)
    except ReadError as error:
        entry = reader.attempts[-1] if reader.attempts else {}
        if (
            error.retry_after
            or not batches.temporary(error.code, entry.get("http"))
            or reader.deadline - time.monotonic() < 3
        ):
            raise
        entry["retry"] = True
        time.sleep(0.6)
        return reader.get(spec.url, **options)


def fetch(source):
    """Return items and a short failure reason. Never expose response bodies or API keys."""
    spec = describe(source)
    reader = Reader(custom=spec.kind == "custom")
    reader.guard = source.get("_guard")
    report = source["_report"] = {"attempts": reader.attempts}
    if spec.kind == "search":
        try:
            values = list(web_search(spec.url))
            report.update(code="ok" if values else "empty", route="搜索 API")
            return values, None
        except ValueError as e:
            report["code"] = "search"
            return [], str(e) if str(e) in (
                "需显式启用搜索和限额",
                "搜索已达日限额",
            ) else "搜索配置或响应无效"
        except httpx.HTTPError:
            report["code"] = "network"
            return [], "搜索请求失败，请检查密钥、网络与限额"
    previous = source.get("_previous", {})
    if batches.holds(previous.get("retry_after")):
        blocked = previous.get("code") == "rate_limit"
        report.update(
            code="rate_limit" if blocked else "retry_after",
            retry_after=previous["retry_after"],
            retry_host=previous.get("retry_host") or urlsplit(spec.url).hostname,
        )
        return [], "上游限流，等待服务方指定的重试时间" if blocked else "等待上游指定的重试时间"
    cache = previous.get("cache")
    if spec.kind == "acl":
        # Reprocess older cached XML once to capture authors, DOI paths and record-level dates.
        report["parser"] = "acl-2"
        if report["parser"] != previous.get("parser"):
            cache = None
    for i, url in enumerate((spec.url, *spec.alternatives)):
        route = "主地址" if i == 0 else "官方备用渠道"
        report.update(route=route, fallback=bool(i))
        try:
            doc = reader.get(url, metadata=cache) if i else primary_read(reader, spec, cache)
            report.update(host=urlsplit(doc.url).hostname, http=doc.status)
            if doc.status == 304:
                report.update(
                    code="unchanged",
                    cache=cache,
                    samples=previous.get("samples", []),
                    newest=previous.get("newest"),
                )
                return [], None
            values = list(channels.parse(spec, doc, reader))
            if not values and i < len(spec.alternatives):
                raise ReadError("empty", "无符合条件的条目")
            report.update(code="ok" if values else "empty")
            # An unchanged index may point at child documents updated in place.
            if (
                values
                and doc.headers
                and spec.kind not in ("dair", "weekly", "robotics", "custom", "radar_links")
                and not doc.url.startswith("https://raw.githubusercontent.com/huggingface/blog/")
            ):
                report["cache"] = dict(url=doc.url, **doc.headers)
            return values, None
        except ReadError as exc:
            code, reason, retry = exc.code, str(exc), exc.retry_after
        except Exception as exc:
            code, reason, retry = "parse", f"解析失败 · {type(exc).__name__}", None
        if code == "rate_limit" and not retry:
            retry = (datetime.now(d.TZ) + timedelta(minutes=30)).isoformat(timespec="seconds")
        if retry:
            last_host = reader.attempts[-1].get("host") if reader.attempts else None
            report.update(retry_after=retry, retry_host=last_host or urlsplit(url).hostname)
        if not i:
            first = report["primary"] = {"code": code, "reason": reason}
            if reader.attempts:
                first.update(
                    {k: reader.attempts[-1][k] for k in ("host", "http") if k in reader.attempts[-1]}
                )
        report.update(code=code)
        last = i >= len(spec.alternatives)
        if last or code in ("blocked", "rate_limit", "address", "redirect", "tls") or retry:
            break
        if code == "proxy_denied" and urlsplit(spec.alternatives[i]).hostname == urlsplit(url).hostname:
            break
    return [], reason


def fetch_timed(source):
    start = time.monotonic()
    try:
        return fetch(source)
    except Exception as exc:
        source.setdefault("_report", {}).update(code="unexpected")
        return [], "读取异常 · " + type(exc).__name__
    finally:
        source["_ms"] = round((time.monotonic() - start) * 1000)


def record(c, store, batch, source, values, error, policy):
    report = source.get("_report", {})
    route = report.get("route", "主地址")
    rows = [row for entry in values if (row := store.accept(source, entry, route))]
    added = sum(v["added"] for v in rows)
    count = len(rows)
    code = report.get("code", "failed" if error else "ok")
    if error:
        state = "等待限流" if code == "rate_limit" else "失败"
    elif code == "unchanged":
        state = "未变化"
        count = source["count"] or 0
    elif not count:
        code = "empty" if not values else "filtered"
        state = "无匹配"
        report.pop("cache", None)
    else:
        state = "备用可用" if report.get("fallback") else "正常"
        report["samples"] = [v["url"] for v in rows[:2]]
        report["newest"] = max((v["published"] for v in rows if v["published"]), default=None)
    attempts = report.get("attempts", [])
    last = attempts[-1] if attempts else {}
    host = (
        report.get("retry_host")
        or (last.get("host") if error else report.get("host"))
        or urlsplit(source["url"]).hostname
    )
    http = last.get("http") if error else report.get("http")
    # A fallback success must keep the failed primary endpoint visible.
    reason = error or (report.get("primary") or {}).get("reason")
    if state == "无匹配":
        reason = "条目被筛选" if values else "没有符合条件的条目"
    report["policy"] = policy
    check_id = d.add(
        c,
        d.source_checks,
        source=source["id"],
        batch=batch,
        state=state,
        code=code,
        reason=reason,
        host=host,
        status_code=http,
        ms=source["_ms"],
        parsed=len(values),
        qualified=count,
        added=added,
        repeated=len(rows) - added,
        details=report,
    )
    if code == "ok" and not error and rows:
        activity.save(c, check_id, rows)
    d.edit(c, d.sources, source["id"], status=state, checked=d.now(), count=count, error=reason)
    return state, added, len(rows) - added


class BatchLimiter:
    """Cap concurrent downloads per host, including alternate routes and child pages."""

    def __init__(self, checks):
        self.slots = {}
        self.waits = {}
        self.gate = Lock()
        for report in checks.values():
            info = report.get("details") or {}
            if report["code"] == "rate_limit":
                self.hold(info.get("retry_host") or report["host"], info.get("retry_after"))

    def hold(self, host, until):
        if not host or not batches.holds(until):
            return
        with self.gate:
            current = self.waits.get(host)
            if not current or datetime.fromisoformat(current) < datetime.fromisoformat(until):
                self.waits[host] = until

    def wait_until(self, host):
        with self.gate:
            until = self.waits.get(host)
        return until if batches.holds(until) else None

    @contextmanager
    def guard(self, host):
        with self.gate:
            if host not in self.slots:
                self.slots[host] = BoundedSemaphore(2)
            slots = self.slots[host]
        with slots:
            if until := self.wait_until(host):
                raise ReadError("rate_limit", "上游限流，本次未发送请求", until)
            try:
                yield
            except ReadError as exc:
                if exc.code == "rate_limit":
                    if not exc.retry_after:
                        exc.retry_after = (datetime.now(d.TZ) + timedelta(minutes=30)).isoformat(
                            timespec="seconds"
                        )
                    self.hold(host, exc.retry_after)
                raise

    def fetch(self, source):
        host = urlsplit(source["url"]).hostname
        until = self.wait_until(host)
        if until and not batches.holds(source.get("_previous", {}).get("retry_after")):
            source["_previous"] = {"code": "rate_limit", "retry_after": until, "retry_host": host}
        source["_guard"] = self.guard
        try:
            result = fetch_timed(source)
        finally:
            source.pop("_guard", None)
        details = source.get("_report") or {}
        if details.get("code") == "rate_limit":
            self.hold(details.get("retry_host") or host, details.get("retry_after"))
        return result


def persist(c, batch, readings, policy, blocked):
    # In sqlite3 legacy transaction mode SAVEPOINT alone would commit each release.
    if c.dialect.name == "sqlite" and not c.connection.driver_connection.in_transaction:
        c.exec_driver_sql("BEGIN IMMEDIATE")
    store = Store(c, blocked)
    errors = []
    for src, (values, error) in readings:
        try:
            with c.begin_nested():
                record(c, store, batch, src, values, error, policy)
        except (
            TypeError,
            ValueError,
            AttributeError,
            OverflowError,
            d.sa.exc.DataError,
            d.sa.exc.IntegrityError,
        ) as exc:
            # A failed entry may have modified in-memory matching indexes before rollback.
            store = Store(c, blocked)
            report = src.setdefault("_report", {})
            report.update(code="invalid_data")
            report.pop("cache", None)
            error = "条目格式错误 · " + type(exc).__name__
            record(c, store, batch, src, [], error, policy)
        if error:
            errors.append(error)
    return errors


def collect(source_id=None, force=False, checkpoint=None, *, scope=None, source_ids=None, job=None):
    started = d.now()
    scope = scope or (batches.SINGLE if source_id is not None else batches.ALL)
    with d.engine.connect() as c:
        f = d.sources.c.enabled.is_(True)
        if source_id is not None:
            f = f & (d.sources.c.id == source_id)
        elif scope in (batches.INITIAL, batches.RECOVERY):
            # Explicit snapshot plus a fresh check; never extend the batch after confirmation.
            ids = set(source_ids or ()) & set(batches.group(c, scope))
            if not ids:
                raise ValueError("当前没有符合条件的公开订阅")
            f = f & d.sources.c.id.in_(ids) & (d.sources.c.kind != "search")
        elif scope != batches.ALL:
            raise ValueError("采集范围有误")
        enabled = d.rows(c, d.sources, f, d.sources.c.id)
        if not enabled:
            raise ValueError("请先启用要采集的订阅源")
        checks = latest(c)
        blocked = [k["word"].casefold() for k in d.rows(c, d.keywords) if k["kind"] == "黑名单"]
        policy = digest("|".join(sorted(blocked)))
    limiter = BatchLimiter(checks)
    for source in enabled:
        prior = (checks.get(source["id"], {}).get("details") or {}).copy()
        if force or policy != prior.get("policy"):
            prior.pop("cache", None)
        source["_previous"] = prior
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(limiter.fetch, src) for src in enabled]
        results = []
        try:
            for future in futures:
                if checkpoint:
                    checkpoint()
                results.append(future.result())
        finally:
            for future in futures:
                future.cancel()
    batch = uuid4().hex
    with d.engine.begin() as c:
        errors = persist(c, batch, zip(enabled, results, strict=True), policy, blocked)
        summary = batches.save(c, batch, scope, started, job)
    if len(errors) == len(results):
        msg = errors[0] if len(results) == 1 else "没有可用来源，请检查订阅和网络"
        # The collection itself completed. Retrying a whole failed run would repeat paid search
        # and sources that denied access. Individual transient reads were already retried once.
        raise ValueError(msg)
    return (
        f"有数据 {summary['available']}/{summary['total']} 源，备用 {summary['backup']}，"
        f"新增 {summary['added']}，重复 {summary['repeated']}，无匹配 {summary['empty']}，"
        f"失败 {summary['failed']}，重试后可用 {summary['recovered_on_retry']}"
    )
