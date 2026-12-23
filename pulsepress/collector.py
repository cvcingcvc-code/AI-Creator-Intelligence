"""Bounded public collection with per-channel diagnostics, validators and provenance."""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

import channels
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


def fetch(source):
    """Return items and a short failure reason. Never expose response bodies or API keys."""
    spec = describe(source)
    reader = Reader(custom=spec.kind == "custom")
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
    if previous.get("retry_after") and datetime.fromisoformat(previous["retry_after"]) > datetime.now(d.TZ):
        report.update(code="rate_limit", retry_after=previous["retry_after"])
        return [], "上游限流，等待服务方指定的重试时间"
    cache = previous.get("cache")
    for i, url in enumerate((spec.url, *spec.alternatives)):
        route = "主地址" if i == 0 else "官方备用渠道"
        report.update(route=route, fallback=bool(i))
        try:
            doc = reader.get(url, metadata=cache)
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
            report["retry_after"] = retry
        if not i:
            report["primary"] = {"code": code, "reason": reason}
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
    host = report.get("host") or last.get("host") or urlsplit(source["url"]).hostname
    http = last.get("http") if error else report.get("http")
    # A fallback success must keep the failed primary endpoint visible.
    reason = error or (report.get("primary") or {}).get("reason")
    if state == "无匹配":
        reason = "条目被筛选" if values else "没有符合条件的条目"
    report["policy"] = policy
    d.add(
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
    d.edit(c, d.sources, source["id"], status=state, checked=d.now(), count=count, error=reason)
    return state, added, len(rows) - added


def collect(source_id=None, force=False, checkpoint=None):
    with d.engine.connect() as c:
        f = d.sources.c.enabled.is_(True)
        if source_id is not None:
            f = f & (d.sources.c.id == source_id)
        enabled = d.rows(c, d.sources, f, d.sources.c.id)
        if not enabled:
            raise ValueError("请先启用要采集的订阅源")
        checks = latest(c)
        blocked = [k["word"].casefold() for k in d.rows(c, d.keywords) if k["kind"] == "黑名单"]
        policy = digest("|".join(sorted(blocked)))
    for source in enabled:
        prior = (checks.get(source["id"], {}).get("details") or {}).copy()
        if force or policy != prior.get("policy"):
            prior.pop("cache", None)
        source["_previous"] = prior
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = [pool.submit(fetch_timed, src) for src in enabled]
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
    added = duplicate = ok = empty = fallback = 0
    with d.engine.begin() as c:
        store = Store(c, blocked)
        for src, (values, error) in zip(enabled, results, strict=True):
            state, new, old = record(c, store, batch, src, values, error, policy)
            ok += int(not error)
            added += new
            duplicate += old
            empty += int(state == "无匹配")
            fallback += int(state == "备用可用")
    if not ok:
        msg = results[0][1] if len(results) == 1 else "没有可用来源，请检查订阅和网络"
        if all(
            s.get("_report", {}).get("code") in ("rate_limit", "blocked", "proxy_denied", "address", "search")
            for s in enabled
        ):
            raise ValueError(msg)
        raise RuntimeError(msg)
    return f"有数据 {ok - empty}/{len(enabled)} 源，备用 {fallback}，新增 {added}，重复 {duplicate}，无匹配 {empty}，失败 {len(enabled) - ok}"
