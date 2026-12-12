"""选题评分：账号相关性25 / 实用价值20 / 趣味15 / 技术学习15 / 真实性15 / 原创空间10。

两段式：
1) 规则分（可复算、可审计，不依赖模型）
2) LLM 校准（可选，只允许 ±8 分偏移，且必须给出理由）
"""

from __future__ import annotations

import re
from typing import Any

# 账号关键词权重（AI Coding / Agent / 开源 / 自动化 / 算力 / 创业）
KEYWORD_WEIGHTS: dict[str, float] = {
    "agent": 1.0, "agents": 1.0, "agentic": 1.0,
    "mcp": 1.0, "a2a": 0.9, "rag": 0.95, "embedding": 0.9,
    "coding": 1.0, "code": 0.7, "developer": 0.8, "ide": 0.7,
    "open source": 0.95, "open-source": 0.95, "github": 0.8,
    "workflow": 0.9, "automation": 0.9, "automate": 0.85,
    "gpu": 0.85, "nvidia": 0.8, "cuda": 0.75, "inference": 0.85,
    "quantization": 0.9, "local model": 0.9, "on-device": 0.85,
    "startup": 0.85, "founder": 0.7, "monetize": 0.8, "business": 0.6,
    "benchmark": 0.6, "eval": 0.65, "context": 0.7, "prompt": 0.6,
    "fine-tune": 0.75, "training": 0.7, "datacenter": 0.7,
    "开源": 0.95, "智能体": 1.0, "自动化": 0.9, "推理": 0.8, "算力": 0.85,
    "创业": 0.85, "变现": 0.8, "工作流": 0.9,
}

# 明确偏离账号定位的方向（不否决，只降相关性）
OFF_TOPIC = [
    "celebrity", "sports", "movie", "recipe", "election", "war", "crypto price",
    "stock price", "weather", "football",
]

# 高实用价值信号
UTILITY_SIGNALS = [
    "tutorial", "how to", "guide", "release", "open source", "free", "tool",
    "library", "cli", "api", "self-host", "local", "setup", "install",
    "教程", "上手", "免费", "开源", "工具",
]

# 趣味 / 反直觉信号
CURIOSITY_SIGNALS = [
    "why", "secret", "actually", "surprising", "mistake", "fail", "myth",
    "nobody", "unexpected", "weird", "contrary", "debunk", "why does",
    "为什么", "竟然", "真相", "误区",
]


def _hits(text: str, words: list[str]) -> int:
    return sum(1 for w in words if w in text)


def rule_score(item: dict[str, Any]) -> dict[str, Any]:
    title = (item.get("title") or "").lower()
    summary = (item.get("summary") or "").lower()
    text = title + " " + summary

    # 1. 账号相关性 25
    kw = 0.0
    for k, w in KEYWORD_WEIGHTS.items():
        if k in text:
            kw += w
    kw = min(kw, 4.0)
    relevance = round(min(25.0, 6.0 + kw * 4.75), 1)

    # 2. 读者实用价值 20
    util_raw = _hits(text, UTILITY_SIGNALS)
    stype = item.get("source_type", "")
    util_bonus = 3.0 if stype in ("repo", "model") else 0.0
    utility = round(min(20.0, 7.0 + util_raw * 2.6 + util_bonus), 1)

    # 3. 趣味性 15
    cur = _hits(text, CURIOSITY_SIGNALS)
    curiosity = round(min(15.0, 7.0 + cur * 2.2), 1)

    # 4. 技术学习价值 15
    tech_bonus = {"paper": 4.0, "repo": 3.0, "model": 3.0, "official": 2.5}.get(stype, 0.0)
    tech_terms = _hits(text, ["architecture", "training", "inference", "benchmark", "algorithm",
                              "kernel", "quantization", "transformer", "diffusion", "论文",
                              "架构", "训练"])
    technical = round(min(15.0, 6.0 + tech_bonus + tech_terms * 1.5), 1)

    # 5. 信息真实性 15
    cred_map = {"high": 15.0, "medium": 10.0, "low": 4.0}
    credibility = cred_map.get(item.get("credibility", "medium"), 10.0)
    if item.get("heat_evidence"):
        credibility = min(15.0, credibility)

    # 6. 原创延伸空间 10
    has_angle = _hits(text, ["why", "how", "what", "why does", "explain", "comparison",
                             "vs", "为什么", "如何", "对比"])
    originality = round(min(10.0, 5.0 + has_angle * 1.5), 1)

    total = round(relevance + utility + curiosity + technical + credibility + originality, 1)

    # 偏离主题惩罚
    off = _hits(text, OFF_TOPIC)
    if off:
        total = round(max(0.0, total - 12.0 * min(off, 2)), 1)

    return {
        "relevance": relevance,
        "utility": utility,
        "curiosity": curiosity,
        "technical": technical,
        "credibility": credibility,
        "originality": originality,
        "total": total,
    }


def rank(items: list[dict[str, Any]], top_k: int = 30) -> list[dict[str, Any]]:
    scored = []
    for it in items:
        s = rule_score(it)
        scored.append({**it, "score": s})
    scored.sort(key=lambda x: x["score"]["total"], reverse=True)

    # 同一来源最多保留 8 条，避免单一源霸屏
    out, per_source = [], {}
    for it in scored:
        src = it.get("source", "?")
        if per_source.get(src, 0) >= 8:
            continue
        per_source[src] = per_source.get(src, 0) + 1
        out.append(it)
        if len(out) >= top_k:
            break
    return out
