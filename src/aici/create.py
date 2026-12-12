"""内容生成：X 稿件 / 小红书科普稿 / 真人互动参考。

约束：
- 必须基于真实研究笔记（knowledge/note-*.json），不基于标题空写。
- 输出稿严格禁写未经核实的数据。
- 每篇稿子都带 sources 字段，供审核环节核对。
"""

from __future__ import annotations

import json
from typing import Any

from .llm import LLMClient, LLMError

STYLE = """你是 @kiYuanly（X）/ 小北的AI实验室（小红书）的内容创作者，说话的是一个真实的AI学习者。

说话方式：
- 口语、直接、有判断，不端着，不用"赋能/抓手/生态"这类词。
- 不吹牛，不说"我做了X年的AI"，不虚构项目成果和收益。
- 可以承认"我也刚搞明白"。
- 短句为主。中文里不夹多余英文。
- 不用 emoji 堆砌，最多一个。
- 不写"以下是""希望对你有帮助""让我们一起"这类废话。"""


def _note_payload(note: dict[str, Any]) -> str:
    keys = [
        "what", "why_now", "problem_solved", "mechanism", "related",
        "how_to_use", "cases", "limits", "business", "analogy",
        "angle_hook", "facts_gap", "confidence",
    ]
    slim = {k: note.get(k) for k in keys if note.get(k)}
    slim["source"] = note.get("source_item", {})
    return json.dumps(slim, ensure_ascii=False, indent=1)[:5200]


X_SYSTEM = STYLE + """

你写 X 帖子。硬规则：
1. 第一句必须能让人停下来，不许用问句凑数，不许"你知道吗"开头。
2. 全文 180-300 字（中文字符），能一口气读完。
3. 必须有一个具体的信息增量：一个机制、一个数字（只能来自素材）、一个判断。
4. 不许编造素材之外的数字、版本、公司动态。
5. 结尾不用号召式互动，不用"你怎么看"，除非帖子本身就是讨论型。
6. 输出 JSON。"""

X_TMPL = """基于下面这份已核实的研究笔记，写 5 篇不同角度的 X 帖子。

【研究笔记】
{note}

【5 篇的角度分配，必须各不相同】
1. curiosity — 趣味科普：从一个反直觉现象切入
2. insight   — 技术观点：给出你自己的判断，允许有争议
3. case      — 真实案例/现象拆解：说清楚发生了什么、为什么
4. practical — 实用技巧：普通人今天能动手做什么
5. discuss   — 讨论型：抛出一个真问题（不是求认同）

【输出 JSON】
{{"posts":[{{
  "angle":"curiosity|insight|case|practical|discuss",
  "hook":"第一句",
  "body":"正文全文",
  "takeaway":"读者能带走的一句话",
  "risk":"可能被质疑的点，以及我的防守依据"
}}]}}"""

XHS_SYSTEM = STYLE + """

你写小红书零基础科普。硬规则：
1. 从读者的生活场景开头，不要从技术定义开头。
2. 全程不用没解释过的术语；必须先给生活类比再给术语。
3. 6 张图，每张只有一个核心信息，图与图之间是递进关系（不是并列罗列）。
4. 每张图给一条独立绘图提示词：浅米白背景、深灰深蓝文字、低饱和蓝绿强调、扁平图标、手机可读、足够留白。
5. 必须落到一个普通人能做的动作。
6. 不编造数据和案例。输出 JSON。"""

XHS_TMPL = """基于下面的研究笔记，写一篇小红书零基础科普。

【研究笔记】
{note}

【输出 JSON】
{{"cover_title":"封面标题（不超过14字，要有钩子但不标题党）",
  "opening":"前3行（手机首屏可见，必须让人想滑下去）",
  "body":"正文（400-600字，分小段）",
  "cards":[{{"no":1,"title":"卡片标题","content":"卡片正文（40字内）","visual":"画面描述（画什么，不要写风格词）","prompt":"完整绘图提示词"}}],
  "action":"读者今天能做的具体动作",
  "hashtags":["标签1","标签2"]}}"""


def gen_x_posts(client: LLMClient, note: dict[str, Any]) -> dict[str, Any]:
    try:
        data = client.chat_json(
            [
                {"role": "system", "content": X_SYSTEM},
                {"role": "user", "content": X_TMPL.format(note=_note_payload(note))},
            ],
            kind="x_posts",
            temperature=0.75,
            max_tokens=2600,
        )
    except LLMError as exc:
        return {"status": "FAIL", "error": str(exc)[:300]}
    posts = data.get("posts") if isinstance(data, dict) else None
    if not posts:
        return {"status": "FAIL", "error": "未返回 posts"}
    return {"status": "PASS", "posts": posts, "source": note.get("source_item", {})}


def gen_xhs(client: LLMClient, note: dict[str, Any]) -> dict[str, Any]:
    try:
        data = client.chat_json(
            [
                {"role": "system", "content": XHS_SYSTEM},
                {"role": "user", "content": XHS_TMPL.format(note=_note_payload(note))},
            ],
            kind="xhs",
            temperature=0.7,
            max_tokens=2800,
        )
    except LLMError as exc:
        return {"status": "FAIL", "error": str(exc)[:300]}
    if not isinstance(data, dict) or "cards" not in data:
        return {"status": "FAIL", "error": "结构缺失"}
    return {"status": "PASS", **data, "source": note.get("source_item", {})}


ENGAGE_SYSTEM = STYLE + """

你在帮我准备"真人互动"参考。注意：我不会自动评论、点赞、转发。你只是在帮我判断哪些讨论值得我亲自去说话。

硬规则：
1. 只从我给的真实帖子里挑，不许编造帖子或链接。
2. 评论方向必须是"我真实的观点+我补充的知识"，不是"学到了""说得对"。
3. 不要写讨好型评论，也不要去杠。
4. 输出 JSON。"""

ENGAGE_TMPL = """下面是我今天采集到的真实帖子（含真实互动数据）。挑出最多 {n} 条值得我亲自参与讨论的，并给出评论方向。

【候选帖子】
{items}

【输出 JSON】
{{"picks":[{{"title":"","url":"","source":"","heat":"真实互动数据原文",
  "background":"讨论背景（50字）",
  "knowledge":"我需要补充的知识（80字，说明白机制）",
  "comment_angle":"我的评论方向（80字，第一人称，有观点）",
  "why_me":"为什么这条值得我说话"}}]}}"""


def gen_engagement(client: LLMClient, items: list[dict[str, Any]], n: int = 10) -> dict[str, Any]:
    slim = [
        {
            "title": i.get("title", "")[:150],
            "url": i.get("url", ""),
            "source": i.get("source", ""),
            "heat": i.get("heat_evidence") or "未知",
            "summary": (i.get("summary") or "")[:260],
        }
        for i in items
    ]
    try:
        data = client.chat_json(
            [
                {"role": "system", "content": ENGAGE_SYSTEM},
                {
                    "role": "user",
                    "content": ENGAGE_TMPL.format(
                        n=n, items=json.dumps(slim, ensure_ascii=False, indent=1)[:6000]
                    ),
                },
            ],
            kind="engagement",
            temperature=0.6,
            max_tokens=2600,
        )
    except LLMError as exc:
        return {"status": "FAIL", "error": str(exc)[:300]}
    if not isinstance(data, dict) or "picks" not in data:
        return {"status": "FAIL", "error": "结构缺失"}
    return {"status": "PASS", "picks": data["picks"]}
