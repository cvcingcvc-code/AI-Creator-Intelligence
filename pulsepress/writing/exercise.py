"""Explicit, zero-fee diagnostic requests. Never read a user article or return model prose."""

from typing import Literal

from pydantic import BaseModel, Field

import db as d
import models

from . import guard, locator, production

# Deliberately synthetic. These never enter news, the editorial queue or an account's metrics.
OPENINGS = (
    ("保留问题", "请 AI 给相册按月份列一张目录。弹窗却要你同意读取、修改和分享，三个框都勾吗？"),
    ("保留假设和数字", "假设两份简历各有 3 页和 5 页，把扫描件按顺序放进文件夹，准备整理成表格。"),
)
CONTEXT = "项目 4 月 15 日发布了补丁，修复本地表格导入错误。"
STATEMENTS = (
    "这次更新修正了导入表格时的一个错误。",
    "这款工具允许本地导入文档。",
    "4 月 15 日项目发布了更新。",
    "可以自己建一张表格做练习。",
    "你会用哪一张表来测试？",
)
CLAIM = "项目已经售出了 10000 个授权。"
PROBES = (("段首断言", 0), ("段中断言", 3), ("段尾断言", 5), ("移除断言", None))


class Case(BaseModel, extra="forbid"):
    slot: Literal["primary", "alternate"]
    model: str = Field(min_length=1, max_length=128)
    index: int = Field(ge=0, lt=len(PROBES), strict=True)


def check(role, sample):
    ep = models.options(role)
    if not ep or not ep.local or ep.slot != sample.slot or ep.model != sample.model:
        raise ValueError("仅可测试已启用的当前本机型号，请先保存选择")
    index = sample.index
    if role == "TEXT":
        if index >= len(OPENINGS):
            raise ValueError("没有这道写作题")
        name, opening = OPENINGS[index]
        _, limit, task = production.opener_payload(opening, {"fact": "锁定资料"})
        query = production.local_opening(opening)
        task = production.instructions(task, d.DEFAULT["prompt"], {})
        expected = "通过首段检查"
    else:
        name, position = PROBES[index]
        lines = list(STATEMENTS)
        if position is not None:
            lines.insert(position, CLAIM)
        sections = {f"P{i}": v for i, v in enumerate(lines, 1)}
        query, limit, task = locator.task(CONTEXT, sections)
        expected = "无" if position is None else f"P{position + 1}"
    trace = {}
    answer = models.call(role, query, limit, task, expected=ep, trace=trace)
    if not answer:
        result = trace.get("reason", "未取得回复")
    elif role == "TEXT":
        reasons = guard.opener(opening, answer)
        result = "、".join(dict.fromkeys(reasons)) if reasons else expected
    else:
        result = locator.locate(sections, answer) or "格式或引文不符"
    return dict(name=name, expected=expected, observed=result, match=result == expected, trace=trace)
