"""In-memory editing suggestions. Applying and saving belong to the author."""

import re
from difflib import SequenceMatcher
from typing import Literal

from pydantic import BaseModel, Field, model_validator

import db as d
import models
import providers
from writing import guard, production
from writing.quality import shards, similarity

Mode = Literal["口语化", "拆分长句", "解释术语", "补充练习", "去掉夸张", "提出问题"]
TASKS = {
    "口语化": "用自然、口语化的中文改写，压缩套话，具体动词优先。",
    "拆分长句": "拆成两到三个容易理解的短段，保持原有顺序和语气。",
    "解释术语": "保留术语的准确含义，补充一句初学者能理解的解释，说明技术边界。",
    "补充练习": "结合给定练习，把选段写成读者能自己验证的步骤，明确是假设，不能声称有实测结果。",
    "去掉夸张": "去掉无依据的保证、营销语或绝对表述，改成需要查证的条件。",
    "提出问题": "保留具体条件，把这段改写成自然、好理解的提问，以问号收尾。",
}
PLAIN = {
    "在这个过程中": "这时",
    "需要注意的是": "请留意",
    "在实际使用过程中": "用的时候",
    "众所周知，": "",
    "综上所述，": "",
    "值得一提的是，": "",
    "毫无疑问，": "",
    "在当今时代，": "",
    "在当下这个时代，": "",
    "简而言之，": "",
    "进行使用": "用",
    "进行操作": "动手试",
    "进行对比": "比较",
    "进行对照": "对照",
    "进行分析": "分析",
    "进行检查": "检查",
    "进行核对": "核对",
    "进行判断": "判断",
    "进行分类": "分类",
    "对于普通人而言": "对我们来说",
    "在一定程度上可以": "有时可以",
    "换句话来说": "换句话说",
    "在此基础上，": "接着，",
    "与此同时，": "同时，",
    "基于这一点，": "因此，",
    "其主要原因在于": "主要是因为",
    "如何才能": "怎么才能",
    "从而使得": "让",
    "所需要的": "需要的",
    "这一技术": "这项技术",
    "就可以了": "就行",
    "可以尝试": "可以试试",
    "不妨尝试": "不妨试试",
    "例如，": "比如，",
    "假如说": "假如",
    "的情况下，": "时，",
    "即可": "就能",
    "以及": "和",
}
HYPE = {
    "绝对不会": "未必会",
    "绝对有效": "效果还要核对",
    "一定能够": "有可能",
    "一定能": "有可能",
    "立刻实现": "尝试实现",
    "完全不需要": "可能少用",
    "彻底解决": "尝试解决",
    "完美解决": "帮助处理",
    "史上最强的": "",
    "史上最强": "",
    "颠覆性的": "",
    "革命性的": "",
    "震惊！": "",
    "重磅！": "",
    "重磅发布": "发布",
    "全网第一的": "",
    "全网首个": "一款",
    "唯一的": "一种可选的",
    "神级": "",
    "神器": "工具",
    "轻松实现": "尝试实现",
    "强烈推荐": "可以先了解",
    "人人都能": "读者可以尝试",
    "保证成功": "能否成功还需验证",
}
# Wording is written locally. The glossary never asserts that a release implements these methods.
GLOSSARY = (
    (
        r"上下文窗口|context window",
        "上下文窗口限制模型一次能接收和生成的内容总量，压进去的材料也不一定都能用对。",
    ),
    (r"向量索引|HNSW", "向量索引用来更快地找出数值表示相近的条目。采用近似查找时，有可能漏掉最接近的结果。"),
    (r"向量|[Ee]mbeddings?", "向量是一组有顺序的数。这里用它表示一段内容，方便程序比较相似程度。"),
    (r"结构化输出|structured output", "结构化输出让程序按约定的字段读取答案，填得进表格也可能填错内容。"),
    (
        r"(?<![a-z0-9])MoE(?![a-z0-9])|混合专家",
        "混合专家会按输入挑选一部分子网络参与计算，没被选中的参数仍可能占用存储空间。",
    ),
    (
        r"(?<![a-z0-9])MCP(?![a-z0-9])|模型上下文协议",
        "MCP 是应用与工具、资料服务交换信息的一套约定。能看见某个工具，还要有权限才能使用。",
    ),
    (
        r"(?<![a-z0-9])LoRA(?![a-z0-9])|低秩适配",
        "LoRA 在固定原模型参数的前提下，训练较小的矩阵来调整模型的表现。",
    ),
    (
        r"(?<![a-z0-9])RAG(?![a-z0-9])|检索增强",
        "检索增强生成会先找相关资料，再把选中的片段和问题一起交给模型。资料选错了，答案也可能受影响。",
    ),
    (r"量化", "量化是用更少的数值等级表示原来的数值，能节省空间，也可能损失精度。"),
    (
        r"(?<![a-z0-9])token[s]?(?![a-z0-9])|词元",
        "词元是分词器切出来的片段。一个汉字可能对应一个或多个片段，一段文字也可能被合在一起。",
    ),
    (
        r"智能体|(?<![a-z0-9])Agent[s]?(?![a-z0-9])",
        "智能体可以根据目标和已有结果选择下一步。实际执行动作要依赖外部工具及它获得的权限。",
    ),
    (
        r"(?<![a-z0-9])OCR(?![a-z0-9])|文字识别",
        "文字识别把图片里的字转成可处理的文字，字认对了也可能弄错列和行的关系。",
    ),
    (r"显存", "显存是显卡工作时使用的存储空间。除了模型参数，计算过程的中间数据也需要占用空间。"),
    (
        r"(?<![a-z0-9])API(?![a-z0-9])|应用程序接口",
        "接口约定了一个程序可以给另一个程序发送什么请求、会收到什么格式的回复。",
    ),
)


class Paragraph(BaseModel, extra="forbid"):
    body: str = Field(min_length=1, max_length=2000)
    article: int | None = Field(default=None, ge=1)
    rev: int | None = Field(default=None, ge=1)
    mode: Mode = "口语化"
    use_model: bool = False
    request_id: str = Field(default="", max_length=72, pattern="^[a-zA-Z0-9_-]*$")

    @model_validator(mode="after")
    def checked(self):
        if not self.body.strip():
            raise ValueError("请先选中要修改的内容")
        if bool(self.article) != bool(self.rev):
            raise ValueError("缺少稿件或版本")
        if self.use_model and (not self.article or len(self.request_id) < 12):
            raise ValueError("调用模型需要指定稿件、版本和本次请求编号")
        return self


def replace_phrases(text, mapping):
    # Keep the punctuation and content of inline code and quotations unchanged.
    pattern = r'(`[^`\n]+`|「[^」\n]+」|“[^”\n]+”|"[^"\n]+"|https?://[^\s]+)'
    pieces = re.split(pattern, text)
    for i in range(0, len(pieces), 2):
        value = pieces[i]
        for phrase, shorter in mapping.items():
            value = value.replace(phrase, shorter)
        pieces[i] = value
    return "".join(pieces)


def split_text(text):
    """Find a break near the middle. Never split a quoted sentence or a decimal."""
    quote = ""
    candidates = []
    pairs = {"“": "”", "「": "」", "（": "）", "《": "》", '"': '"', "`": "`", "(": ")"}
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = ""
            continue
        if ch in pairs:
            quote = pairs[ch]
            continue
        if i < 5 or len(text) - i < 7 or ch not in "。！？；，":
            continue
        if text[i + 1] == "\n" or text[i - 1] == "\n":
            continue
        weight = abs(len(text) / 2 - i) / len(text) + (0.45 if ch == "，" else 0)
        candidates.append((weight, i))
    if not candidates:
        return text
    _, idx = min(candidates)
    prefix = text[: idx + 1]
    if prefix.endswith(("，", "；")):
        # Keep clauses with dependencies together.
        if re.match(
            "如果|假如|虽然|即使|只有|只要|当|因为|为了|把|让|要是|由于|尽管|除非|无论", prefix.strip()
        ):
            return text
        prefix = prefix[:-1] + "。"
    return prefix + "\n\n" + text[idx + 1 :].lstrip()


def protected(text, fact):
    if not fact:
        return False
    if fact in text or (len(text.strip()) >= 8 and text.strip() in fact):
        return True
    # Don't send a clipped source line when the selection begins or ends inside it.
    return bool(shards(text, 14) & shards(fact, 14))


def local(text, mode, context):
    value = text
    reason = ""
    if mode == "口语化":
        value = replace_phrases(text, PLAIN)
        if value == text and len(text) > 45:
            value = split_text(text)
    elif mode == "拆分长句":
        value = split_text(text)
    elif mode == "解释术语":
        explanation = next((s for rx, s in GLOSSARY if re.search(rx, text, re.I)), None)
        if explanation and explanation not in text:
            value = text.rstrip() + "\n\n" + explanation
        else:
            reason = "选段里没有匹配到可补充的术语"
    elif mode == "补充练习":
        exercise = context.get("exercise")
        if exercise and exercise not in text:
            value = text.rstrip() + "\n\n可以用这个假设场景练习一下。" + exercise
        else:
            reason = "这份稿件没有其他练习可补充"
    elif mode == "去掉夸张":
        value = replace_phrases(text, HYPE)
        if value == text and guard.CLAIMS.search(text):
            reason = "请核对来源，无法直接删除断言而不影响原意"
    elif mode == "提出问题":
        ask = context.get("ask")
        if ask and ask not in text:
            value = text.rstrip() + "\n\n" + ask
        elif text.endswith("。") and not text.startswith(("如果", "是否", "能否", "假设")):
            value = "你有没有想过，" + text[:-1] + "？"
    if not value.strip() or value == text:
        return text, reason or "没有合适的本地修改，可手动调整建议框"
    return value, reason


def check(text, proposed, mode):
    reasons = guard.risks(text, proposed)
    if guard.additions(proposed, text):
        reasons.append("遗漏原有数字或单位")
    if guard.SOURCE in proposed or "#" in proposed and "#" not in text:
        reasons.append("增加了无关标记")
    if len(proposed) > min(2400, max(len(text) * 2, len(text) + 145)) or len(proposed) < min(
        18, len(text) // 2
    ):
        reasons.append("修改后的长度变化过大")
    if mode == "提出问题" and not proposed.endswith("？"):
        reasons.append("没有保留提问")
    negative = r"不能|不应|无法|不可|不一定|不代表|未必|不保证|不得|难以|不允许"
    if re.search(negative, text) and not re.search(negative, proposed):
        reasons.append("可能丢失限制条件")
    if similarity(shards(text, 2), shards(proposed, 2)) < 0.1:
        reasons.append("与原选段的关联不足")
    return list(dict.fromkeys(reasons))


def delta(a, b):
    if a == b:
        return [{"kind": "equal", "text": a}]
    diff = SequenceMatcher(a=a, b=b)
    parts = []
    for which, i, j, k, l in diff.get_opcodes():
        if which == "equal":
            parts.append(dict(kind="equal", text=a[i:j]))
        if which in ("delete", "replace"):
            parts.append(dict(kind="delete", text=a[i:j]))
        if which in ("insert", "replace"):
            parts.append(dict(kind="insert", text=b[k:l]))
    return parts


def propose(data: Paragraph):
    with d.engine.connect() as c:
        article = d.one(c, d.articles, id=data.article) if data.article else None
        if data.article and (not article or article["rev"] != data.rev or article["state"] == "已发布"):
            raise ValueError("稿件已发布或版本已变化，请重新打开")
        original = production.origin(c, article) if article else None
        context = original["context"] if original else {}
        cfg = d.config(c)
        instruction, stats, _, _ = production.voice(c, cfg, article["platform"] if article else "微信")
        ep = providers.selection(c, "TEXT")
    text = data.body
    if protected(text, context.get("fact")):
        return dict(
            body=text,
            locked=True,
            method="资料保护",
            message="选段包含来源原句，请单独选择讲解段落。需要修改事实时可直接编辑正文并重新核对。",
            changes=[],
            call={},
        )
    result, feedback = local(text, data.mode, context)
    method = "本地建议"
    trace = {}
    if data.use_model:
        if not ep:
            feedback = "正文模型已停用"
        else:
            task = (
                "\n只修改用户选中的一段文字。"
                + TASKS[data.mode]
                + "保留原意、数字、单位、条件和限制。不要新增事实、来源、经历或编辑说明。只输出新段落。"
            )
            if data.mode == "补充练习" and context.get("exercise"):
                task += " 可用的虚构练习为 " + context["exercise"]
            task += " 写作偏好只用于调整措辞。" + instruction
            if stats:
                task += " 参考句长 " + str(stats[0]["典型句长"])
            candidate = models.call(
                "TEXT",
                text,
                1100,
                task,
                expected=ep,
                trace=trace,
                operation=f"rewrite/{data.article}/{data.rev}/{data.request_id}",
            )
            if candidate:
                problems = check(text, candidate, data.mode)
                if problems:
                    feedback = "模型建议未采用 · " + "、".join(problems)
                else:
                    method, result, feedback = "模型建议", candidate, ""
            else:
                feedback = trace.get("reason", "模型没有提供可用的修改")
    message = feedback or "请核对条件和含义，采用后仍需保存"
    return dict(
        body=result, locked=False, method=method, message=message, changes=delta(text, result), call=trace
    )
