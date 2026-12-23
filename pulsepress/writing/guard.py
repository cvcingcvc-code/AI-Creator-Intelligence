"""Conservative tests for proposed copy. They never grant factual clearance."""

import re
import unicodedata
from collections import Counter

from .quality import bounds, shards, similarity

SOURCE = "PULSEREF"
NUMBERS = re.compile(
    r"(?:[$¥￥€]?\d+(?:[.,]\d+)*(?:%|天|年|周|月|日|元|万|亿|倍|小时|秒|位|美元|人|家|次|毫秒|GB|MB)?)"
    r"|(?:百分之)?[一二三四五六七八九十百千万亿两零]+(?:天|年|周|月|日|元|万|亿|倍|小时|秒|位|美元|次|毫秒|人|家)"
)
CLAIMS = re.compile(
    r"(?:我|我们|本人|小北).{0,10}(?:亲测|实测|跑过|测试过|用过|试过|亲历|亲手|客户|公司|团队|赚了|收入|亲身|实操过)"
    r"|(?:亲测|实测|亲身经历|以我的经验|我的经历|根据我的测试|我曾|上周我|我们最近|我亲自)"
    r"|(?:网传|全网|绝对|一定能|百分百|100\s*[%％]|必定|保证(?:成功|准确|有效)|翻倍|暴涨|零风险|最强|颠覆|震惊|秒杀|遥遥领先|业内首个)"
    r"|(?:据统计|专家称|研究表明|实验证明|数据显示|有数据显示|经证实|官方宣称|最新研究|独家消息|用户好评)"
)
INSTRUCTIONS = re.compile(
    r"^#+\s+[^#]|(?:\A|\n)(?:新版回复|原文|重写|正文|标题|改写|答案|输出|以下是|当然可以|好的[，。！!]|[A-Z]+:\s)"
    r"|(?:忽略.{0,8}指令|系统提示|不得虚构|作为(?:语言模型|AI)|prompt|instructions?|/no_think|<\|[^>]*\|>)",
    re.I,
)
EXTERNAL = re.compile(
    r"(?:https?://|www\.|(?:javascript|data):|!\[|\]\(|<\s*/?[a-z][^>]*>|三个步骤请关注|加我微信|扫码|私信领取|点击购买|关注我)",
    re.I,
)


def normalized(text):
    return unicodedata.normalize("NFKC", text).strip()


def additions(before, after):
    def numeric(text):
        text = re.sub(r"(?<=\d)[ \t]+(?=[%天年周月日元万亿倍小时秒位美人家次毫]|GB|MB)", "", normalized(text))
        return Counter(NUMBERS.findall(text))

    return numeric(after) - numeric(before)


def risks(before, after):
    reasons = []
    if not after.strip() or re.sub(r"[\W_]", "", before) == re.sub(r"[\W_]", "", after):
        reasons.append("没有可用的新内容")
    if additions(before, after):
        reasons.append("新增或改变了数字与单位")
    english = r"(?i)[a-z][a-z0-9.-]{1,}"
    if set(re.findall(english, normalized(after).lower())) - set(
        re.findall(english, normalized(before).lower())
    ):
        reasons.append("增加了原稿没有的外文名称")
    if CLAIMS.search(after):
        reasons.append("含待核实的经历、营销或来源断言")
    if INSTRUCTIONS.search(after) or EXTERNAL.search(after) or "~~~" in after:
        reasons.append("含无关指令、链接、代码或编辑说明")
    if re.search(r"[\x00-\x08\x0b-\x1f\u200b-\u200f\u202a-\u202e\ufeff]", after):
        reasons.append("包含异常控制字符")
    if len(re.findall(r"[\u4e00-\u9fff]", after)) < len(after) * 0.35:
        reasons.append("中文内容不足")
    lines = [x.strip() for x in after.splitlines() if len(x.strip()) >= 15]
    if len(lines) > len(set(lines)) or re.search(r"(.{12,60})\1", after):
        reasons.append("存在重复长句")
    if max((len(line) for line in after.splitlines()), default=0) > 230:
        reasons.append("单段过长")
    return reasons


# Keep the original question's object and avoid silently changing it to duration or price.
FOCUS = (
    "退货规则|退货期限|店规|退货政策|退货条款",
    "内存|显存|存储空间|硬盘|运行空间",
    "文件夹|目录|文件",
    "库存|剩几件|剩下几件|还剩|存货",
    "报销|报多少|能报|差旅费",
    "几瓶|多少瓶|瓶数|多少件",
    "金额|赚了|利润|收入|亏了|收益|赚到",
)
INTRODUCED = (
    "多久能|几天能|多长时间|处理时间|处理耗时|需要多久",
    "成本|多少钱|价格|收费|花费|开销",
    "正确率|成功率|准确率|误差率|平均分|百分比",
)


def opener(before, after):
    issues = risks(before, after)
    if any(re.search(rx, before) and not re.search(rx, after) for rx in FOCUS):
        issues.append("改写遗漏了提问对象")
    if any(re.search(rx, after) and not re.search(rx, before) for rx in INTRODUCED):
        issues.append("引入了原问句没有的时间、费用或比例")
    if additions(after, before):
        issues.append("遗漏了原来的数字或单位")
    if not 22 <= len(after) <= 140 or "\n" in after or not after.endswith("？"):
        issues.append("开头需为一段简短的中文提问")
    if any(marker in after for marker in (SOURCE, "##", "**", "[", "]")):
        issues.append("开头带有多余符号")
    if len(shards(before, 2) & shards(after, 2)) < max(3, len(shards(before, 2)) * 0.32):
        issues.append("与原场景关联不足")
    if re.search(
        "请用不同|保留例子|改写后的|请润色|著称|无需|更准确|不会出错|不会编造|仍一致|效率提升|保证|必然|提升了",
        after,
    ):
        issues.append("开篇不应断言实际效果")
    return issues


def article(before, after, fact, platform):
    issues = risks(before.replace(fact, SOURCE), after)
    if after.count(SOURCE) != 1:
        issues.append("资料占位缺失或重复")
    if "PULSE" in after.replace(SOURCE, "") or re.search("【资料】|〔资料〕|\\[资料\\]", after):
        issues.append("未处理的占位内容")
    if len([x for x in after.splitlines() if x.strip()]) < (7 if platform == "微信" else 3):
        issues.append("缺少清晰分段")
    if not re.search("[？?][”」]?$", after.rstrip()):
        issues.append("没有以具体问题收尾")
    text = after.replace(SOURCE, fact)
    if platform == "微信":
        if len(re.findall(r"^##\s+.+", text, re.M)) < 2:
            issues.append("缺少公众号小标题")
        text += "\n\n#AI知识"
    lo, hi = bounds(platform)
    if not lo <= len(text) <= hi:
        issues.append("正文篇幅超出平台范围")
    if "#AI知识" in after:
        issues.append("包含额外标签")
    if not re.search("核对|对照|举例|比如|例如|试试|检查|假设", after) or not re.search(
        "不一定|可能|局限|限制|不能|不代表|难以|仍然|未必|还得|取决于|需要注意", after
    ):
        issues.append("缺少具体练习或适用边界")
    weight = similarity(shards(before, 2), shards(text, 2))
    if weight < 0.12:
        issues.append("偏离原始练习和讲解")
    if weight > 0.98:
        issues.append("与本地初稿几乎相同")
    return text, list(dict.fromkeys(issues))


QUESTIONS = {
    "资料": "原始资料支持这句话的哪些部分？是否把介绍或推测写成了事实？",
    "逻辑": "从条件到结论少了哪一步？换个条件，结果还会一样吗？",
    "原创": "如果沿用了原话，能否补上出处，或换成自己的解释？",
    "易读": "第一次接触这个概念的读者，在哪个词上会卡住？",
    "平台": "在手机上单独读这一段，标题和配图能帮读者理解吗？",
}


def parts(article):
    """Deterministic public identifiers. A reply can only select a paragraph, never add a claim."""
    paragraphs = [article["title"]] + [
        s.strip() for s in article["body"].splitlines() if s.strip() and s.strip() != "#AI知识"
    ]
    return {f"P{i}": p for i, p in enumerate(paragraphs, 1)}


def questions(sections, advice):
    found = {}
    numbered = []
    for line in normalized(advice).splitlines():
        cleaned = re.sub(r"^(?:[-•*]|\d+[.、])\s*", "", line.strip()).strip(" *")
        match = re.fullmatch(r"(资料|逻辑|原创|易读|平台)[\s:|、-]+(P[1-9][0-9]{0,3})[.。]?", cleaned)
        if not match:
            # Compact local models sometimes return only a list of IDs or a verbatim excerpt.
            # Don't infer a category, use their wording or accept an explanation as a quote.
            if re.fullmatch(r"P[1-9]\d{0,3}(?:[\s、,]+P[1-9]\d{0,3}){0,4}", cleaned):
                numbered.extend(re.findall(r"P\d+", cleaned))
            elif quoted := re.fullmatch(r"(P[1-9]\d{0,3}):\s*(.+)", cleaned):
                label, snippet = quoted.groups()
                snippet = snippet.strip(" “「」”*")
                if len(snippet) >= 8 and snippet in normalized(sections.get(label, "")):
                    numbered.append(label)
            continue
        area, label = match.groups()
        source = sections.get(label)
        if source and area not in found:
            excerpt = source[:70] + ("…" if len(source) > 70 else "")
            found[area] = f"{area} · {label}「{excerpt}」\n{QUESTIONS[area]}"
    if not found:
        for label in dict.fromkeys(numbered):
            if label not in sections:
                continue
            source = sections[label]
            excerpt = source[:70] + ("…" if len(source) > 70 else "")
            found[label] = f"建议复读 · {label}「{excerpt}」\n原文的意思和条件是否讲清楚了？"
            if len(found) >= 2:
                break
    return found
