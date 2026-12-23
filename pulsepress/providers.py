"""Resolve server-side model slots. Public responses never contain credentials or provider bodies."""

from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx

import db as d
from correlate import digest
from webread import TLS, public_url

PROVIDERS = {
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "compatible": "",
    "local": "http://127.0.0.1:11434/v1",
}
LABELS = {"TEXT": "正文创作", "REVIEW": "独立审核", "IMAGE": "封面素材", "EMBED": "向量检索"}
SLOTS = ("primary", "alternate")
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_./@:+-]{0,127}")
probe_lock = threading.Lock()
processing = set()


@dataclass(frozen=True)
class Endpoint:
    role: str
    slot: str
    provider: str
    model: str
    url: str = field(repr=False)
    key: str = field(repr=False)
    host: str
    allowed: tuple[str, ...]
    rate: float
    errors: tuple[str, ...]
    configured: bool

    @property
    def local(self):
        return self.provider == "local"

    @property
    def signature(self):
        return digest("|".join([self.role, self.slot, self.provider, self.model, self.url]))

    @property
    def headers(self):
        return {"Authorization": "Bearer " + self.key} if self.key else {}

    def block(self):
        if self.errors:
            return "、".join(self.errors)
        if self.local:
            return "" if os.getenv("PULSE_ENABLE_LOCAL") == "1" else "本地接口开关关闭"
        if os.getenv("PULSE_ENABLE_PAID") != "1":
            return "服务端付费开关关闭"
        if self.rate <= 0:
            return "缺少价格上限"
        return ""


def validate(role, slot):
    if role not in LABELS or slot not in SLOTS:
        raise ValueError("未知模型角色或配置组")


def endpoint(role, slot="primary", model=""):
    validate(role, slot)
    prefix = role + ("_ALT" if slot == "alternate" else "") + "_"

    def env(field):
        return os.getenv(prefix + field, "").strip()

    given = env("PROVIDER").casefold()
    provider = given or "compatible"
    key = env("API_KEY")
    base = env("BASE_URL").rstrip("/")
    default = env("MODEL")
    configured = bool(given or key or base or default or env("MODELS"))
    errors = []
    url, host = "", ""
    if provider not in PROVIDERS:
        errors.append("供应商名称无效")
        provider = "unknown"
    else:
        url = base or PROVIDERS[provider]
        try:
            u = urlsplit(url)
            if (
                not u.hostname
                or u.username is not None
                or u.password is not None
                or u.fragment
                or u.query
                or re.search(r"[\s\\\x00-\x1f]", url)
            ):
                raise ValueError
            if provider == "local":
                if (
                    u.scheme not in ("http", "https")
                    or u.hostname not in ("127.0.0.1", "localhost", "::1")
                    or not u.port
                ):
                    raise ValueError
            else:
                public_url(url)
                if provider in ("openai", "deepseek", "gemini") and url != PROVIDERS[provider]:
                    raise ValueError
            if (
                not re.fullmatch(r"/?[\w./-]*", u.path)
                or ".." in u.path
                or (key and len(key) > 6 and key in url)
            ):
                raise ValueError
            host = u.hostname
        except ValueError:
            errors.append(
                "需有效的服务端基础地址" if provider != "local" else "本地地址须为本机回环地址和明确端口"
            )
            url = ""
    if provider != "local" and not key:
        errors.append("未配置密钥")
    if key and (not key.isascii() or not key.isprintable() or re.search(r"\s", key)):
        errors.append("密钥格式无效")
    candidates = [default, *re.split(r"[,，]", env("MODELS"))]

    def valid(v):
        return (
            ID.fullmatch(v)
            and ".." not in v
            and "://" not in v
            and not v.lower().startswith(("sk-", "sk_", "aiza", "ghp_"))
            and not (key and len(key) > 6 and key in v)
        )

    allowed = tuple(dict.fromkeys(v.strip() for v in candidates if valid(v.strip())))[:30]
    selected = model or default
    if not selected and allowed:
        selected = allowed[0]
    if selected not in allowed:
        errors.append("未设置可用型号" if not selected else "型号已移除或不合法")
        selected = ""
    if provider == "deepseek" and role not in ("TEXT", "REVIEW"):
        errors.append("DeepSeek 预设仅用于对话角色")
    if provider == "gemini" and role == "IMAGE":
        errors.append("Gemini 图片需要另配支持图像生成的兼容端点")
    try:
        rate = float(env("USD_EACH" if role == "IMAGE" else "USD_PER_MILLION"))
        if not 0 < rate <= 1_000_000 or not math.isfinite(rate):
            rate = 0
    except ValueError:
        rate = 0
    return Endpoint(
        role,
        slot,
        provider,
        selected,
        url,
        key,
        host,
        allowed,
        rate if provider != "local" else 0,
        tuple(errors),
        configured,
    )


def selection(c, role):
    item = d.one(c, d.settings, name="role_" + role)
    value = item["value"] if item else {}
    slot = value.get("slot", "primary")
    if slot == "disabled":
        return None
    ep = endpoint(role, slot, value.get("model", ""))
    # A changed server target may not silently receive drafts intended for another provider.
    if value.get("target") and value["target"] != digest(ep.provider + "|" + ep.url):
        return None
    return ep


def choose(c, role, slot, model):
    if role not in LABELS:
        raise ValueError("未知角色")
    if slot == "disabled":
        value = dict(slot=slot)
    else:
        ep = endpoint(role, slot, model)
        if ep.errors or model not in ep.allowed:
            raise ValueError("请在服务端配置该选项，再选择允许的型号")
        value = dict(slot=slot, model=ep.model, target=digest(ep.provider + "|" + ep.url))
    d.put(c, d.settings, dict(name="role_" + role), value=value)


def daily(c):
    rows = d.rows(c, d.usage, d.usage.c.created.startswith(d.now()[:10]))
    total = dict(
        tokens=sum(r["tokens"] for r in rows),
        cost=round(sum(r["cost"] for r in rows), 10),
        requests=len(rows),
    )
    total["failures"] = sum("降级" in r["status"] for r in rows)
    return total


def breaker(c, ep):
    if not ep or ep.errors:
        return ""
    table = d.call_details
    cutoff = (datetime.now(d.TZ) - timedelta(minutes=10)).isoformat(timespec="seconds")
    calls = d.rows(
        c, table, (table.c.signature == ep.signature) & (table.c.created >= cutoff), table.c.id.desc(), 2
    )
    if len(calls) == 2 and all(r["outcome"] == "failed" for r in calls):
        return "连续两次失败，暂缓调用至 " + (
            datetime.fromisoformat(calls[-1]["created"]) + timedelta(minutes=10)
        ).strftime("%H:%M:%S")
    return ""


def reason(c, ep, config, usage):
    if not ep:
        return "角色已停用或服务地址已改变"
    if message := ep.block():
        return message
    if usage["tokens"] >= config["tokens"]:
        return "未设置每日 Token 上限" if not config["tokens"] else "当日 Token 上限已达到"
    if not ep.local and usage["cost"] >= config["budget"]:
        return "未设置每日美元预算" if not config["budget"] else "当日费用上限已达到"
    return breaker(c, ep)


def status(c):
    cfg = d.config(c)
    usage = daily(c)
    roles = []
    for role, title in LABELS.items():
        ep = selection(c, role)
        slots = []
        for slot in SLOTS:
            option = ep if ep and ep.slot == slot else endpoint(role, slot)
            if slot == "alternate" and not option.configured:
                continue
            slots.append(
                dict(
                    slot=slot,
                    provider=option.provider,
                    model=option.model,
                    host=option.host,
                    allowed=option.allowed,
                    rate=option.rate,
                    configured=option.configured,
                    errors=option.errors,
                    probe_ready=not option.errors and (not option.local or not option.block()),
                )
            )
        last = None
        last_call = None
        if ep and not ep.errors:
            t = d.model_checks
            history = d.rows(c, t, t.c.signature == ep.signature, t.c.id.desc(), 1)
            last = history[0] if history else None
            t = d.call_details
            calls = d.rows(c, t, t.c.signature == ep.signature, t.c.id.desc(), 1)
            last_call = calls[0] if calls else None
        block = reason(c, ep, cfg, usage)
        roles.append(
            dict(
                role=role,
                title=title,
                slot=ep.slot if ep else "disabled",
                model=ep.model if ep else "",
                slots=slots,
                last=last,
                last_call=last_call,
                blocked=block,
                ready=not block,
            )
        )
    return dict(
        roles=roles,
        usage=usage,
        paid=os.getenv("PULSE_ENABLE_PAID") == "1",
        local=os.getenv("PULSE_ENABLE_LOCAL") == "1",
    )


MESSAGES = {
    400: "请求格式与供应商不兼容",
    401: "身份验证失败",
    403: "上游拒绝访问或无权限",
    404: "找不到接口或型号",
    405: "接口不支持此请求方式",
    408: "上游响应超时",
    413: "请求内容过大",
    422: "参数不被接受",
    429: "上游限流或额度不足",
}


def failure(exc):
    if isinstance(exc, httpx.ProxyError):
        return "代理拒绝连接 (403)" if "403" in str(exc) else "网络代理不可用"
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return f"HTTP {code} · " + MESSAGES.get(code, "服务异常" if code >= 500 else "请求未成功")
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "请求超时"
    if isinstance(exc, httpx.HTTPError):
        return "TLS 证书校验失败" if "CERTIFICATE_VERIFY_FAILED" in str(exc) else "连接失败"
    return "返回内容与接口格式不符"


def response_json(response, max_bytes, deadline):
    """Bound decoded bytes as they arrive. A dribbling peer also has a wall-time cap."""
    response.raise_for_status()
    body = bytearray()
    for chunk in response.iter_bytes(64 * 1024):
        if time.monotonic() >= deadline:
            raise TimeoutError
        if len(body) + len(chunk) > max_bytes:
            raise ValueError("服务响应过大")
        body.extend(chunk)
    obj = json.loads(body)
    if not isinstance(obj, dict):
        raise ValueError("需要对象响应")
    return obj


def listing(ep):
    # Probe the documented model directory only. Never fall back to a chat or image request.
    deadline = time.monotonic() + 15
    with httpx.stream(
        "GET",
        ep.url + "/models",
        headers=ep.headers,
        timeout=8,
        verify=TLS,
        trust_env=not ep.local,
        follow_redirects=False,
    ) as response:
        data = response_json(response, 2_000_000, deadline)["data"]
    if not isinstance(data, list) or len(data) > 10_000:
        raise ValueError("无有效模型列表")
    ids = {x["id"] for x in data if isinstance(x, dict) and isinstance(x.get("id"), str)}
    if ep.provider == "gemini":
        ids = {model.removeprefix("models/") for model in ids}
    matches = [name for name in ep.allowed if name in ids]
    return len(ids), matches


def probe(role, slot="primary", model=""):
    ep = endpoint(role, slot, model)
    if ep.errors:
        raise ValueError("、".join(ep.errors))
    if ep.local and ep.block():
        raise ValueError(ep.block())
    start = time.monotonic()
    with probe_lock:
        if ep.signature in processing:
            raise ValueError("已有相同检测在运行")
        processing.add(ep.signature)
    try:
        status = None
        try:
            count, matches = listing(ep)
            status = 200
            if ep.model in matches:
                state = "目录可见"
                detail = "目录包含目标型号。尚需实际调用验证角色权限与输出格式"
            else:
                state = "目录未列出"
                detail = "目录可读，未找到目标型号。请确认名称和访问范围"
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError, RecursionError) as exc:
            if isinstance(exc, httpx.HTTPStatusError):
                status = exc.response.status_code
            state = "无法确认" if status in (404, 405) else "检测失败"
            detail = failure(exc)
            if status in (404, 405):
                detail += "。服务或未提供模型列表，未发送生成请求"
            count = None
            matches = []
        row = dict(
            role=role,
            slot=slot,
            provider=ep.provider,
            host=ep.host,
            model=ep.model,
            signature=ep.signature,
            state=state,
            detail=detail,
            status_code=status,
            visible=count,
            matches=matches,
            ms=round((time.monotonic() - start) * 1000),
        )
        with d.engine.begin() as c:
            rid = d.add(c, d.model_checks, **row)
            return d.one(c, d.model_checks, id=rid)
    finally:
        with probe_lock:
            processing.discard(ep.signature)
