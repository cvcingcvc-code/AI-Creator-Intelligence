"""Render only facts in the recorded metadata, with the scope of the attribution visible."""

import re
from datetime import date

from . import changes


def plain(value, max_chars=56):
    text = re.sub(r"[\x00-\x1f<>*\[\]#\x60{}]+", " ", value or "")
    text = re.sub(r"\s+", " ", text).strip(" 。；，")
    return text if len(text) <= max_chars else text[: max_chars - 1].rstrip() + "…"


def date_label(iso, short):
    try:
        day = date.fromisoformat(iso[:10])
    except (ValueError, TypeError):
        return ""
    return ("" if short else f"{day.year} 年 ") + f"{day.month} 月 {day.day} 日，"


def topic_label(ref, short=False):
    title = plain(ref.get("title"), 32 if short else 56)
    name = plain(ref.get("name"), 30)
    version = plain(ref.get("version"), 40)
    channel = ref.get("channel", "")
    when = date_label(ref.get("published"), short)
    if channel in ("项目发布", "发行登记") or (not channel and " 发布 " in title):
        version = version or title.partition(" 发布 ")[-1]
        if not version:
            return when + f"{name} 有一条" + ("发行记录" if channel == "发行登记" else "更新说明")
        if channel == "发行登记":
            return when + f"{name} 的发行记录里列出了 {version}"
        return when + f"{name} 发布了 {version}"
    if channel == "官方教程":
        return when + f"{name} 收录了一篇教程"
    if channel == "机构项目":
        return f"{name} 的公开项目里可以找到 {title}"
    if channel in ("预印本", "会议论文", "期刊论文"):
        return when + f"{name} 收录了一项研究"
    if ref.get("time_label") == "项目标注日期":
        project = name.partition(" · ")[0]
        return f"{project} 的项目说明里有一条更新"
    if channel == "机构声明":
        return when + f"{name} 刊登了一篇文章"
    if channel in ("媒体报道", "作者评论"):
        return when + f"{name} 刊登了《{title}》"
    # An index date is not a publication date. A second-hand title is not a verified event.
    return f"{name} 收录了一条待核实的线索《{title}》"


def news(ref, signal, short=False):
    label = topic_label(ref, short)
    if change := changes.detail(ref, signal):
        return label + "。" + change["short" if short else "long"]
    if signal.anchor:
        # Exact feature descriptions are authored against a narrow phrase. Do not extrapolate
        # to product support, measured results or the author's own experience.
        term = signal.phrase or f"提到了 {signal.anchor}"
        if ref.get("channel") in ("机构声明", "官方教程", "机构项目", "会议论文", "期刊论文", "预印本"):
            return (
                f"{label}，文中{term}。" if ref.get("channel") != "机构项目" else f"{label}。项目简介{term}。"
            )
        if ref.get("channel") in ("项目发布", "发行登记"):
            if ref.get("channel") == "项目发布":
                return f"{label}。更新说明里{term}。"
            return f"{label}。条目介绍{term}。"
        return f"{label}。题名或摘要{term}。"
    title = plain(ref.get("title"), 36 if short else 64)
    if ref.get("time_label") == "项目标注日期":
        return f"{label}，写的是「{title}」。"
    if ref.get("channel") in ("会议论文", "期刊论文", "预印本", "机构声明", "官方教程"):
        return f"{label}，题名是《{title}》。"
    return label + "。"
