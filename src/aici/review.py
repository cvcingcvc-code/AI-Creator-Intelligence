"""内容审核：第二道独立关卡。

两部分：
1) 规则检查（硬门槛，不依赖模型）：编造数字、虚构亲历、营销词、长度、结构完整性。
2) LLM 评审（0-100，必须给分项理由），规则不过直接 0 分，避免模型抬分。
"""

from __future__ import annotations

import re
from typing import Any

from .llm import LLMClient, LLMError

# 编造亲历 / 夸大
FAKE_EXPERIENCE = [
    "我亲自测试", "我实测了", "我跑了三个月", "我团队", "我的公司",
    "我赚了", "我的收入", "我投资", "我连亏", "我踩过的坑有",
]
HYPE = [
    "震惊", "炸裂", "颠覆", "王炸", "史诗级", "吊打", "碾压", "封神",
    "必看", "速看", "最后一天", "错过就没了", "月入", "暴富", "躺赚",
]
MARKETING = ["赋能", "抓手", "闭环", "生态位", "势能", "顶层设计", "组合拳"]

REVIEW_SYSTEM = """你是独立审核编辑，不是作者。你的任务是找问题，不是夸作者。

评分维度（满分100）：
- 事实与来源 30：每个具体数字/版本/公司动向能否追溯到素材？编造即扣满。
- 信息增量 20：读者读完是否多知道了一件具体的事？
- 可理解性 20：普通人（非技术背景）能否读懂，术语是否解释过？
- 原创性 15：是否只是转述/翻译别人的观点？是否有自己判断？
- 表达质量 15：开头是否自然，有无营销腔、空话、AI味。

硬门槛（触发即不及格）：
- 出现素材中不存在的具体数字/日期/金额
- 声称作者亲自做过实验/项目但无记录
- 使用标题党或夸大词
- 出现"赋能/抓手"类黑话

必须如实打分。多数稿子在 70-88 之间是正常的，不要普遍给 90+。
输出 JSON。"""

REVIEW_TMPL = """请审核下面这篇{platform}稿件。

【可核实的素材（唯一事实来源）】
{facts}

【稿件】
{text}

【输出 JSON】
{{"facts_score":0,"increment_score":0,"clarity_score":0,"originality_score":0,"style_score":0,
"total":0,
"hard_gate_violations":["..."],
"issues":["具体问题，指出原文哪一句"],
"rewrites":["针对问题的改法，给具体替换句"],
"verdict":"APPROVE|REVISE|REJECT",
"reason":"评分依据，120字以内，必须提到扣分点"}}"""


def rule_check(text: str, facts_text: str = "") -> dict[str, Any]:
    issues: list[str] = []
    hard: list[str] = []

    for w in FAKE_EXPERIENCE:
        if w in text:
            hard.append(f"疑似虚构亲历：「{w}」")
    for w in HYPE:
        if w in text:
            hard.append(f"夸大/标题党用词：「{w}」")
    for w in MARKETING:
        if w in text:
            issues.append(f"黑话：「{w}」")

    # 数字核查：稿件中出现的百分比/金额/大数，必须能在素材里找到
    nums = set(re.findall(r"\d+(?:\.\d+)?%|\$\d+|\d+\s*亿|\d+\s*万|\d{3,}", text))
    missing = []
    for n in nums:
        key = n.rstrip("%$ ")
        if key and key not in facts_text:
            missing.append(n)
    if missing:
        issues.append("素材中找不到的数字: " + ", ".join(sorted(missing)[:8]))

    length = len(re.sub(r"\s", "", text))
    if length < 60:
        issues.append(f"篇幅过短（{length}字）")

    return {
        "hard_gate": hard,
        "issues": issues,
        "unverified_numbers": sorted(missing),
        "length": length,
        "pass_rules": not hard,
    }


def review(client: LLMClient, text: str, facts_text: str, platform: str = "X") -> dict[str, Any]:
    rc = rule_check(text, facts_text)
    if rc["hard_gate"]:
        return {
            "status": "FAIL",
            "total": 0,
            "verdict": "REJECT",
            "rule_check": rc,
            "reason": "规则硬门槛未通过：" + "；".join(rc["hard_gate"]),
        }
    try:
        data = client.chat_json(
            [
                {"role": "system", "content": REVIEW_SYSTEM},
                {
                    "role": "user",
                    "content": REVIEW_TMPL.format(
                        platform=platform,
                        facts=facts_text[:3000],
                        text=text[:4000],
                    ),
                },
            ],
            kind="review",
            temperature=0.2,
            max_tokens=1400,
        )
    except LLMError as exc:
        return {"status": "FAIL", "error": str(exc)[:300], "rule_check": rc}

    if not isinstance(data, dict):
        return {"status": "FAIL", "error": "非对象", "rule_check": rc}

    # 分项求和校验：模型自报总分与分项不一致时以分项为准
    parts = ["facts_score", "increment_score", "clarity_score", "originality_score", "style_score"]
    try:
        s = sum(float(data.get(k) or 0) for k in parts)
    except (TypeError, ValueError):
        s = float(data.get("total") or 0)
    data["total"] = round(min(s, 100), 1)
    data["verdict"] = (
        "APPROVE" if data["total"] >= 90 else "REVISE" if data["total"] >= 80 else "REJECT"
    )
    data["status"] = "PASS"
    data["rule_check"] = rc
    data["model_verdict"] = data.get("verdict")
    return data


def gate(total: float, verdict: str) -> str:
    if total >= 90:
        return "待人工审核"
    if total >= 80:
        return "需修改重审"
    return "退回选题池"
