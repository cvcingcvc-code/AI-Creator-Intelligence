"""Reproducible overlap measures for local drafts. These are not plagiarism verdicts."""

import re
from collections import Counter
from itertools import combinations
from statistics import mean


def paragraphs(body):
    return {
        line.strip() for line in body.splitlines() if len(line.strip()) >= 18 and not line.startswith(">")
    }


def shards(body, n=8):
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", body.lower())
    return {text[i : i + n] for i in range(len(text) - n + 1)}


def similarity(left, right):
    return len(left & right) / max(1, len(left | right))


def stats(articles):
    bodies = [a["body"] for a in articles]
    parts = Counter(line for body in bodies for line in paragraphs(body))
    grams = [shards(body) for body in bodies]
    pairs = [similarity(left, right) for left, right in combinations(grams, 2)]
    return dict(
        count=len(bodies),
        minimum=min(map(len, bodies), default=0),
        maximum=max(map(len, bodies), default=0),
        total=parts.total(),
        repeats=parts.total() - len(parts),
        mean=round(mean(pairs), 5) if pairs else None,
        maximum_overlap=round(max(pairs), 5) if pairs else None,
    )


def bounds(platform):
    return (800, 1600) if platform == "微信" else (300, 700)


def requirements(fields, platform):
    issues = []
    lo, hi = bounds(platform)
    if not lo <= len(fields["body"]) <= hi:
        issues.append("篇幅超出建议范围")
    if len(set(fields["titles"])) != 5 or fields["title"] not in fields["titles"]:
        issues.append("缺少五个不同备选标题或推荐标题")
    if platform == "小红书" and max(map(len, fields["titles"])) > 20:
        issues.append("笔记标题超过二十字符")
    if "#AI知识" not in fields["tags"] + fields["body"]:
        issues.append("缺少知识标签")
    if "？" not in fields["body"][-150:]:
        issues.append("缺少结尾提问")
    if re.search(r"\{(?:flow|why|news|check|ask|concept|hook|risk|label|example)\}", fields["body"]):
        issues.append("内容字段未替换")
    if re.search(r"我实测|我赚|全网第一|100%|绝对有效|我的亲身经历", fields["body"]):
        issues.append("个人经历或绝对表述需要事实支持")
    return issues
