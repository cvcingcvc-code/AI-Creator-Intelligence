"""Editorial page templates. All coordinates are in export pixels."""

import re

from . import icons
from .canvas import Canvas
from .typography import length

LABELS = {
    "封面": "技术科普",
    "动态": "公开资料",
    "原理": "概念拆解",
    "原理图": "工作原理",
    "实践": "动手练习",
    "提醒": "适用边界",
    "互动": "一起讨论",
}


def frame(c, record, watermark, wx):
    p = c.p
    label = LABELS.get(record["kind"], record["kind"])
    top = 78 if wx else 93
    c.rect(70, top - 26, 52, 52, 15, p.brand)
    c.star(96, top, 19, p.inverse)
    c.text("AI 知识", (140, top - 30, 125, 60), 34, bold=True, tone=p.brand)
    c.path([(284, top - 15), (275, top + 15)], p.mid, 4)
    c.text(label, (304, top - 30, 380, 60), 31, bold=True, tone=p.muted)
    if not wx:
        number = record["position"] + 1
        total = record.get("_total") or 0
        if total >= number and total <= 8:
            c.rect(742, top - 4, 169, 8, 4, p.rule)
            c.rect(742, top - 4, 169 * number / total, 8, 4, p.brand)
        c.text(f"{number:02}", (937, top - 29, 73, 58), 42, tone=p.brand, bold=True, align="right")
    y = c.h - (90 if wx else 115)
    c.rect(68, y, c.w - 136, 2, 1, p.rule)
    if watermark:
        c.text(
            watermark,
            (68, y + 11, c.w - 136, c.h - y - 21),
            27 if wx else 32,
            tone=p.brand,
            bold=True,
            align="right",
            minimum=20,
        )


def cover_page(c, v, wx, art):
    p = c.p
    if wx:
        title = (71, 137, 768, 231)
        subtitle = (78, 393, 742, 79)
        c.text(v["heading"], title, 80, minimum=30, bold=True, leading=1.25, balance=True, headline=True)
        c.rect(74, 395, 9, 71, 4, p.brand)
        c.text(v["content"], (105, subtitle[1], 715, subtitle[3]), 40, tone=p.brand, bold=True)
        if art:
            c.illustration(art, 886, 83, 386)
        else:
            c.circle(1079, 272, 197, p.light)
            icons.draw(c, v["motif"], 858, 90, 453)
    else:
        title = (70, 178, 940, 362)
        c.text(v["heading"], title, 119, minimum=38, bold=True, leading=1.21, balance=True, headline=True)
        chip = min(940, round(length(v["content"], 46, True)) + 86)
        c.rect(70, 584, chip, 94, 47, p.brand)
        c.text(
            v["content"], (91, 592, chip - 42, 76), 46, minimum=24, tone=p.inverse, bold=True, align="center"
        )
        if art:
            c.illustration(art, 260, 723, 560)
        else:
            c.rect(70, 738, 940, 529, 58, p.light)
            icons.draw(c, v["motif"], 217, 738, 646)


def heading(c, v, wx, wide):
    x, y, width, height = (70, 124, 940, 154) if wx else (70, 170, 940, 214)
    c.text(
        v["heading"],
        (x, y, width if wide else width - 240, height),
        64 if wx else 82,
        minimum=25,
        bold=True,
        balance=True,
        leading=1.23,
    )
    if not wide:
        if wx:
            icons.draw(c, v["motif"], 820, 112, 183)
        else:
            icons.draw(c, v["motif"], 777, 173, 239)


def knowledge(c, v, wx, top, bottom):
    p = c.p
    content = v["content"]
    h = bottom - top
    first, stop, rest = content.partition("。")
    # Set the event date separately. Preserve original details and their order.
    if not wx and v["kind"] == "动态" and len(content) < 144 and stop and rest.strip() and len(rest) <= 76:
        date = re.match(r"^(?:\d{4} 年 )?\d{1,2} 月 \d{1,2} 日，", first)
        header = first[len(date[0]) :] if date else first
        c.rect(68, top, 944, h, 40, p.paper)
        c.rect(68, top, 14, h, 7, p.brand)
        if date:
            c.text(date[0].rstrip("，"), (140, top + 64, 818, 62), 42, tone=p.brand, bold=True)
        c.text(
            header + stop,
            (140, top + (143 if date else 56), 818, 242 if date else 329),
            68,
            minimum=26,
            bold=True,
            balance=True,
        )
        c.rect(140, top + 426, 814, 3, 1, p.rule)
        c.text(rest, (140, top + 472, 818, 315), 58, minimum=26, leading=1.45)
        return
    if not wx and v["kind"] == "提醒" and len(content) < 78:
        c.rect(68, top, 944, h, 42, p.ink)
        c.circle(192, top + 118, 56, p.pop)
        c.rect(185, top + 83, 14, 44, 7, "#113245")
        c.circle(192, top + 144, 8, "#113245")
        c.text(
            content,
            (136, top + 216, 808, h - 295),
            73,
            tone=p.background,
            minimum=37,
            bold=True,
            leading=1.45,
        )
        return
    if not wx and v["kind"] == "互动" and stop and rest.strip() and len(rest) < 75 and len(first) < 45:
        c.text(first + stop, (72, top, 936, 229), 54, minimum=30, leading=1.46)
        c.rect(68, top + 277, 944, h - 332, 55, p.brand)
        c.path([(188, bottom - 60), (270, bottom - 60), (193, bottom)], fill=p.brand)
        c.text(rest, (127, top + 301, 817, h - 382), 68, minimum=30, bold=True, tone=p.inverse, balance=True)
        return
    if not wx and v["kind"] == "实践" and len(content) < 120:
        segments = [s.strip() for s in re.split("(?<=。)", content) if s.strip()]
        if 2 <= len(segments) <= 3 and max(map(len, segments)) <= 60:
            gap = 33
            line = (h - (len(segments) - 1) * gap) // len(segments)
            for i, item in enumerate(segments):
                y = top + i * (line + gap)
                c.rect(68, y, 944, line, 27, p.paper)
                c.rect(110, y + line // 2 - 28, 56, 56, 16, None, p.brand, 5)
                c.text(item, (211, y + 23, 759, line - 46), 53, minimum=26, leading=1.37)
            return
    c.rect(68, top, 944, h, 38, p.paper)
    c.rect(120, top + 40, 94, 10, 5, p.brand)
    c.text(content, (120, top + 76, 840, h - 122), 55 if wx else 62, minimum=23 if wx else 27, leading=1.55)


def process(c, parts, wx, top, bottom):
    p = c.p
    gap = 41 if wx else 66
    h = (bottom - top - 2 * gap) // 3
    for i, label in enumerate(parts):
        y = top + i * (h + gap)
        color = p.brand if i != 2 else p.ink
        c.rect(68, y, 944, h, 31, p.paper)
        r = 39 if wx else 55
        x = 146 if wx else 176
        c.circle(x, y + h / 2, r, color)
        c.text(
            f"{i + 1}",
            (x - r, y + h // 2 - r, 2 * r, 2 * r),
            40 if wx else 49,
            tone=p.inverse if i != 2 else p.background,
            bold=True,
            align="center",
        )
        left = x + r + 40
        c.text(
            label, (left, y + 12, 966 - left, h - 24), 48 if wx else 55, minimum=22, balance=True, bold=True
        )
        if i < 2:
            arrow(c, x, y + h + 5, gap - 11)


def arrow(c, x, y, length):
    tip = 9 if length < 32 else 14
    c.path([(x, y), (x, y + length)], c.p.brand, 5)
    c.path([(x - tip, y + length - tip), (x, y + length), (x + tip, y + length - tip)], c.p.brand, 5)


def architecture(c, parts, wx, top, bottom):
    p = c.p
    gap = 16 if wx else 28
    h = (bottom - top - 2 * gap) // 3
    for i, label in enumerate(parts):
        y = top + i * (h + gap)
        x = 68 + (2 - i) * 48
        c.rect(x, y, c.w - 2 * x, h, 26, p.paper)
        c.rect(x + 18, y + 18, 140, h - 36, 16, p.ink if i == 2 else p.brand)
        c.text(
            ("应用", "服务", "基础")[i],
            (x + 18, y + 16, 140, h - 32),
            38,
            tone=p.background if i == 2 else p.inverse,
            bold=True,
            align="center",
        )
        c.text(
            label,
            (x + 187, y + 16, c.w - 2 * x - 222, h - 32),
            46 if wx else 53,
            minimum=22,
            bold=True,
            balance=True,
        )


def compare(c, parts, wx, top, bottom):
    p = c.p
    for i, label in enumerate(parts):
        x = 68 + 486 * i
        c.rect(x, top, 458, bottom - top, 32, p.paper)
        c.rect(x + 35, top + 36, 83, 78, 22, p.brand if i == 0 else p.ink)
        c.text(
            "AB"[i],
            (x + 35, top + 36, 83, 78),
            44,
            bold=True,
            tone=p.inverse if i == 0 else p.background,
            align="center",
        )
        c.text(
            label,
            (x + 35, top + 146, 388, bottom - top - 184),
            46 if wx else 55,
            minimum=22,
            balance=True,
            vertical="top",
            bold=True,
        )


def timeline(c, parts, wx, top, bottom):
    p = c.p
    if not wx:
        c.rect(133, top + 35, 7, bottom - top - 70, 3, p.mid)
        h = (bottom - top - 60) // 3
        for i, label in enumerate(parts):
            y = top + i * (h + 30)
            c.circle(136, y + h // 2, 41, p.brand)
            c.text(f"{i + 1}", (96, y + h // 2 - 37, 80, 74), 42, tone=p.inverse, bold=True, align="center")
            c.rect(222, y, 792, h, 31, p.paper)
            c.text(label, (258, y + 20, 720, h - 40), 50, minimum=22, bold=True, balance=True)
        return
    c.rect(222, top + 45, 636, 7, 3, p.mid)
    for i, label in enumerate(parts):
        x = 68 + 320 * i
        c.circle(x + 152, top + 48, 42, p.brand)
        c.text(f"{i + 1}", (x + 110, top + 6, 84, 84), 42, tone=p.inverse, bold=True, align="center")
        c.rect(x, top + 124, 304, bottom - top - 124, 27, p.paper)
        c.text(
            label,
            (x + 23, top + 151, 258, bottom - top - 180),
            44,
            minimum=22,
            bold=True,
            align="center",
            balance=True,
        )


def make_page(v, platform, watermark, fmt, art=None):
    wx = platform == "微信"
    front = v["template"] == "封面"
    w, h = (1350, 600) if wx and front else (1080, 920 if wx else 1440)
    c = Canvas(w, h, v["theme"], v["accent"], fmt)
    frame(c, v, watermark, wx)
    if front:
        cover_page(c, v, wx, art)
        return c
    layout = v["template"]
    single = layout == "知识"
    heading(c, v, wx, not single)
    top, bottom = (300, 791) if wx else (438, 1274)
    if single:
        knowledge(c, v, wx, top, bottom)
    else:
        render = {"流程": process, "架构": architecture, "对比": compare, "时间线": timeline}[layout]
        parts = [s.strip() for s in v["content"].split("|")]
        if len(parts) != (2 if layout == "对比" else 3):
            raise ValueError("版式和分项数量不匹配")
        render(c, parts, wx, top, bottom)
    return c
