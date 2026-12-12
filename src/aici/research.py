"""深度研究（分字段生成，避免长 JSON 被截断）。

策略：
- 分两批请求：批1 = 是什么/为什么/解决了什么；批2 = 原理/用法/案例/局限/商业/类比/角度。
- 每批请求输出上限 2600，若仍截断则自动降为单字段请求。
- 未拿到字段一律留空字符串，并在 missing_fields 记录，禁止用套话填充。
"""

from __future__ import annotations

import json
from typing import Any

from .llm import LLMClient, LLMError

SYSTEM = """你是我的技术研究搭档，读者是普通人。我是 AI 学习者与实践者，不是资深技术专家。

硬性规则（违反即报废）：
1. 只能使用我给的素材。素材没有的版本号、参数、日期、金额、用户数，绝对不许写。
2. 不确定就写 "未核实"，并把该点写进 facts_gap。
3. 不要写新闻摘要，要解释机制：为什么这样、底层在做什么。
4. 生活类比要具体到能画面化，不要"就像汽车需要油"这种空泛比喻。
5. 只输出 JSON 对象，不要 markdown 围栏，不要省略号，字符串内不要换行。"""

BASIC_TMPL = """基于素材，回答三个问题，输出 JSON：
{{"what":"这是什么（80-140字，说人话）",
"why_now":"为什么现在出现（外部条件+技术前置+动机）",
"problem_solved":"旧方案具体哪里痛，它怎么解决"}}

【素材】
标题：{title}
来源：{source} / 可信度 {credibility}
摘要：{summary}"""

DEEP_TMPL = """基于素材，回答下面的问题，输出 JSON：
{{"mechanism":"底层原理，分层解释，可用箭头，不用术语堆砌",
"related":["关联的AI技术/概念"],
"how_to_use":"普通人今天能怎么用（具体判断标准或操作；素材没写功能就不要编）",
"cases":["真实案例（必须来自素材；没有就写 素材未提供可验证案例）"],
"limits":["局限/风险/不适用场景"],
"business":"商业价值，区分「已验证」与「推测」",
"analogy":"具体、画面化的生活类比，3句以内",
"angle_hook":"一个反常识的切入角度，一句话",
"facts_gap":["素材未覆盖、需要我核实的点"],
"confidence":"high|medium|low"}}

【素材】
标题：{title}
来源：{source} / 可信度 {credibility}
摘要：{summary}"""

DEEP_TMPL_MINI = """基于素材，只回答一个问题，输出 JSON：{{"mechanism":"底层原理，分层解释，可用箭头，不用术语堆砌"}}
【素材】标题:{title} 摘要:{summary}"""


def _material(item: dict[str, Any], evidence: str = "") -> dict[str, str]:
    return {
        "title": item.get("title", ""),
        "source": f"{item.get('source','')}",
        "credibility": item.get("credibility", "medium"),
        "summary": ((item.get("summary") or "")[:1400] + ("\n[原文]" + evidence[:1800] if evidence else "")),
    }


def research_item(client: LLMClient, item: dict[str, Any], evidence: str = "") -> dict[str, Any]:
    m = _material(item, evidence)
    note: dict[str, Any] = {
        "status": "PASS",
        "source_item": {
            "id": item.get("id"),
            "title": item.get("title"),
            "url": item.get("url"),
            "source": item.get("source"),
            "published_at": item.get("published_at"),
        },
        "missing_fields": [],
        "errors": [],
    }

    # 批 1
    try:
        d1 = client.chat_json(
            [{"role": "system", "content": SYSTEM},
             {"role": "user", "content": BASIC_TMPL.format(**m)}],
            kind="research", temperature=0.45, max_tokens=2400,
        )
        if isinstance(d1, dict):
            note.update({k: d1.get(k, "") for k in ("what", "why_now", "problem_solved")})
    except LLMError as exc:
        note["errors"].append(f"batch1: {exc}"[:300])

    # 批 2
    try:
        d2 = client.chat_json(
            [{"role": "system", "content": SYSTEM},
             {"role": "user", "content": DEEP_TMPL.format(**m)}],
            kind="research", temperature=0.45, max_tokens=2600,
        )
        if isinstance(d2, dict):
            for k in ("mechanism", "related", "how_to_use", "cases", "limits",
                      "business", "analogy", "angle_hook", "facts_gap", "confidence"):
                if d2.get(k):
                    note[k] = d2[k]
    except LLMError as exc:
        note["errors"].append(f"batch2: {exc}"[:300])
        # 降级：单字段重取 mechanism
        try:
            d3 = client.chat_json(
                [{"role": "system", "content": SYSTEM},
                 {"role": "user", "content": DEEP_TMPL_MINI.format(**m)}],
                kind="research", temperature=0.45, max_tokens=1600,
            )
            if isinstance(d3, dict) and d3.get("mechanism"):
                note["mechanism"] = d3["mechanism"]
        except LLMError as exc2:
            note["errors"].append(f"mechanism-retry: {exc2}"[:300])

    required = ["what", "why_now", "problem_solved", "mechanism", "how_to_use", "analogy"]
    note["missing_fields"] = [k for k in required if not note.get(k)]
    if len(note["missing_fields"]) >= 4:
        note["status"] = "FAIL"
    return note


def to_markdown(note: dict[str, Any], item: dict[str, Any]) -> str:
    def bl(v: Any) -> str:
        if isinstance(v, list):
            return "\n".join(f"- {x}" for x in v) or "- （素材未提供）"
        return f"- {v}" if v else "- （未获取）"

    gaps = [k for k in note.get("missing_fields", [])]
    gap_block = bl(gaps) if gaps else "- （无）"

    return f"""# {item.get('title','')}

| 字段 | 值 |
|---|---|
| 来源 | {item.get('source','')} |
| 原始链接 | {item.get('url','')} |
| 发布时间（北京） | {item.get('published_at_bj') or item.get('published_at') or '未知'} |
| 来源可信度 | {item.get('credibility','')} |
| 热度证据 | {item.get('heat_evidence') or '未知（无真实互动数据）'} |
| 研究置信度 | {note.get('confidence') or '未获取'} |
| 采集时间 | {item.get('collected_at','')} |

## 1. 是什么
{note.get('what') or '（未获取）'}

## 2. 为什么现在出现
{note.get('why_now') or '（未获取）'}

## 3. 解决了什么问题
{note.get('problem_solved') or '（未获取）'}

## 4. 底层原理
{note.get('mechanism') or '（未获取）'}

## 5. 关联技术
{bl(note.get('related'))}

## 6. 普通人怎么用
{note.get('how_to_use') or '（未获取）'}

## 7. 真实案例
{bl(note.get('cases'))}

## 8. 局限与风险
{bl(note.get('limits'))}

## 9. 商业价值
{note.get('business') or '（未获取）'}

## 10. 生活类比
> {note.get('analogy') or '（未获取）'}

## 可创作切入角度
**{note.get('angle_hook') or '（未获取）'}**

## 事实缺口（需人工核实）
{bl(note.get('facts_gap'))}

## 生成警告
缺失字段：{gap_block}
"""
