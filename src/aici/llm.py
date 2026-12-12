"""LLM 客户端（OpenAI 兼容），带用量记账、重试、超时与预算上限。"""

from __future__ import annotations

import json
import re
import os
import time
from dataclasses import dataclass, field
from typing import Any

import requests

from . import config


class LLMError(RuntimeError):
    pass


class BudgetExceeded(LLMError):
    pass


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls: int = 0
    failures: int = 0
    latency_ms: int = 0
    by_kind: dict[str, dict[str, int]] = field(default_factory=dict)

    def add(self, kind: str, pt: int, ct: int, ms: int) -> None:
        self.prompt_tokens += pt
        self.completion_tokens += ct
        self.calls += 1
        self.latency_ms += ms
        b = self.by_kind.setdefault(kind, {"prompt": 0, "completion": 0, "calls": 0})
        b["prompt"] += pt
        b["completion"] += ct
        b["calls"] += 1

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def as_dict(self) -> dict[str, Any]:
        return {
            "calls": self.calls,
            "failures": self.failures,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "latency_ms": self.latency_ms,
            "by_kind": self.by_kind,
        }


class LLMClient:
    """同步客户端。max_calls / max_tokens 用于硬预算，防止循环消耗。"""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: int = 300,
        max_retries: int = 2,
        max_calls: int = 400,
        max_tokens: int = 3_000_000,
    ) -> None:
        config.load_dotenv()
        self.base_url = (base_url or os.environ.get("AICI_LLM_BASE_URL") or "").rstrip("/")
        self.api_key = api_key or os.environ.get("AICI_LLM_API_KEY") or ""
        self.model = model or os.environ.get("AICI_LLM_MODEL") or "deepseek-v4.1-flash-1017"
        self.timeout = timeout
        self.max_retries = max_retries
        self.max_calls = max_calls
        self.max_tokens = max_tokens
        self.usage = Usage()
        self._session = requests.Session()

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    def _check_budget(self) -> None:
        if self.usage.calls >= self.max_calls:
            raise BudgetExceeded(f"已用调用数 {self.usage.calls} 达到上限 {self.max_calls}")
        if self.usage.total_tokens >= self.max_tokens:
            raise BudgetExceeded(f"已用 token {self.usage.total_tokens} 达到上限 {self.max_tokens}")

    def ping(self) -> dict[str, Any]:
        if not self.configured:
            return {"status": "BLOCKED", "reason": "未配置 AICI_LLM_BASE_URL / AICI_LLM_API_KEY"}
        try:
            r = self._session.get(
                f"{self.base_url}/models",
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=20,
            )
            return {
                "status": "PASS" if r.ok else "FAIL",
                "http": r.status_code,
                "model": self.model,
                "base_url": self.base_url,
            }
        except Exception as exc:  # noqa: BLE001
            return {"status": "FAIL", "reason": str(exc)[:200]}

    def chat(
        self,
        messages: list[dict[str, str]],
        kind: str = "general",
        temperature: float = 0.7,
        max_tokens: int = 2000,
        json_mode: bool = False,
    ) -> str:
        if not self.configured:
            raise LLMError("LLM 未配置")
        self._check_budget()

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            t0 = time.time()
            try:
                r = self._session.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    timeout=self.timeout,
                )
                ms = int((time.time() - t0) * 1000)
                if r.status_code == 429 or r.status_code >= 500:
                    raise LLMError(f"HTTP {r.status_code}: {r.text[:200]}")
                if not r.ok:
                    raise LLMError(f"HTTP {r.status_code}: {r.text[:300]}")
                data = r.json()
                u = data.get("usage") or {}
                self.usage.add(
                    kind,
                    int(u.get("prompt_tokens") or 0),
                    int(u.get("completion_tokens") or 0),
                    ms,
                )
                content = (data["choices"][0]["message"].get("content") or "").strip()
                if not content:
                    raise LLMError("空响应")
                return content
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                self.usage.failures += 1
                if attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))
        raise LLMError(f"调用失败(已重试 {self.max_retries} 次): {last_err}")

    def chat_json(
        self,
        messages: list[dict[str, str]],
        kind: str = "general",
        temperature: float = 0.4,
        max_tokens: int = 2000,
    ) -> Any:
        """JSON 调用：截断/坏格式时自动放大额度重试一次。"""
        attempts = [(max_tokens, False), (min(int(max_tokens * 1.8), 8000), True)]
        last: Exception | None = None
        for mt, stricter in attempts:
            msgs = messages
            if stricter:
                msgs = [
                    {"role": "system",
                     "content": "输出必须是一个完整、可解析的 JSON 对象。不要 markdown 围栏，"
                                "不要注释，不要省略号，字符串内不要出现未转义的换行符。宁可精简内容也要闭合 JSON。"},
                    *messages,
                ]
            raw = self.chat(
                msgs, kind=kind, temperature=temperature, max_tokens=mt, json_mode=True
            )
            try:
                return parse_json_loose(raw)
            except Exception as exc:  # noqa: BLE001
                last = exc
                continue
        raise LLMError(f"JSON 解析失败: {last}")


def _repair_truncated(s: str) -> str | None:
    """尽力修复被截断的 JSON：补齐未闭合字符串与括号。"""
    in_str = False
    esc = False
    stack: list[str] = []
    for ch in s:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if stack and stack[-1] == ch:
                stack.pop()
    if not stack and not in_str:
        return s
    fixed = s
    if esc:
        fixed = fixed[:-1]
    if in_str:
        fixed += '"'
    # 去掉悬空的逗号/冒号结尾
    fixed = fixed.rstrip()
    while fixed and fixed[-1] in ",:":
        fixed = fixed[:-1].rstrip()
    fixed += "".join(reversed(stack))
    return fixed


def parse_json_loose(raw: str) -> Any:
    """容忍 ```json 围栏、前后噪声、尾随逗号与截断的 JSON 解析。"""
    s = raw.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3]
    s = s.strip()
    candidates = [s]
    start = min([i for i in (s.find("{"), s.find("[")) if i >= 0], default=-1)
    if start > 0:
        candidates.insert(0, s[start:])
    for c in candidates:
        # 优先用 raw_decode：只吃第一个完整对象，忽略尾部噪声
        try:
            obj, _end = json.JSONDecoder().raw_decode(c)
            return obj
        except json.JSONDecodeError:
            pass
        for attempt in (c, _repair_truncated(c), re.sub(r",\s*([}\]])", r"\1", c)):
            if not attempt:
                continue
            try:
                return json.loads(attempt)
            except json.JSONDecodeError:
                continue
    raise ValueError(f"无法解析 JSON（长度 {len(s)}）")


def client_from_env(max_calls: int = 400) -> LLMClient:
    """从 WorkBuddy 当前模型配置或 .env 构造客户端。"""
    base = os.environ.get("AICI_LLM_BASE_URL")
    key = os.environ.get("AICI_LLM_API_KEY")
    model = os.environ.get("AICI_LLM_MODEL")

    if not (base and key):
        # 回退：读取 WorkBuddy 本地模型配置（key 只留在内存，不落盘）
        try:
            mp = os.path.expanduser("~/.workbuddy/models.json")
            with open(mp, encoding="utf-8") as f:
                cfg = json.load(f)
            if cfg:
                base = base or cfg[0].get("url")
                key = key or cfg[0].get("apiKey")
                model = model or cfg[0].get("id")
        except Exception:  # noqa: BLE001
            pass

    return LLMClient(base_url=base, api_key=key, model=model, max_calls=max_calls)
