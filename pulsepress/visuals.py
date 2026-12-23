"""Render the same layout to PNG and portable UTF-8 SVG, without a network call."""

import base64
from html import escape
from io import BytesIO
from threading import BoundedSemaphore

from PIL import Image, ImageDraw

import db as d
import draft_history as history
import writing
from artwork import icons, pages
from artwork.canvas import THEMES
from artwork.typography import font
from writing import production

# Keep peak temporary raster buffers bounded when the browser requests a whole gallery.
_RENDER_SLOTS = BoundedSemaphore(3)


def plan(a, e, k, ref, *, fact=None):
    lesson = writing.library().get(k["concept"])
    primary = icons.motif_for(lesson.key if lesson else "")
    diagram = ("原理图", k["concept"] + "如何运作？", e["analysis"]["steps"], "流程")
    items = [("封面", a["title"], k["concept"], "封面"), diagram]
    if a["platform"] == "小红书":
        signal = writing.select(ref, k["concept"])
        current = signal.lesson.concept == k["concept"]
        statement = fact or (writing.news(ref, signal) if current else e["title"])
        question = signal.lesson.ask if current else "你最想复查哪一步？"
        items = [
            items[0],
            ("动态", "原文说了什么？", statement, "知识"),
            ("原理", k["concept"], k["explanation"], "知识"),
            diagram,
            ("实践", "试试这个场景", k["sample"], "知识"),
            ("提醒", "容易踩的坑", k["caution"] + "。", "知识"),
            ("互动", "换你来判断", f"可以核对{e['analysis']['check']}。{question}", "知识"),
        ]
    return items, primary


def generate(aid):
    with d.engine.begin() as c:
        a = d.one(c, d.articles, id=aid)
        if d.one(c, d.assets, article=aid):
            return "已保留现有配图"
        if a["state"] != "待审核" or a["fact_check"] == "已核验":
            raise ValueError("请先保存新版本再生成配图")
        a = history.acquire(c, aid, a["rev"])
        if d.one(c, d.assets, article=aid):
            return "已保留现有配图"
        k = d.one(c, d.cards, topic=a["topic"])
        e = d.one(c, d.events, id=d.one(c, d.topics, id=a["topic"])["event"])
        note = production.sources(c, a)
        origin = production.origin(c, a)
        style = (origin or {}).get("context", {}).get("style", {})
        theme = style.get("theme", "薄荷")
        accent = style.get("accent") or THEMES[theme][3]
        items, primary = plan(
            a, e, k, note["evidence"][0] if note else {}, fact=(origin or {}).get("context", {}).get("fact")
        )
        for i, (kind, title, content, template) in enumerate(items):
            vid = d.add(
                c,
                d.assets,
                article=aid,
                position=i,
                kind=kind,
                heading=title,
                content=content,
                template=template,
                accent=accent,
                updated=d.now(),
            )
            motif = {"动态": "材料", "互动": "对话", "实践": "命令", "提醒": "检查"}.get(kind, primary)
            d.add(c, d.visual_styles, asset=vid, theme=theme, motif=motif)
        # A broken layout must not be silently counted as a usable image.
        watermark = history.book(c, a)["watermark"]
        for item in history.collect(c, aid):
            render(item, a["platform"], watermark, "svg")
        history.attach_initial(c, a)
    return f"#{aid} 生成 {len(items)} 张"


def render(v, platform, watermark, fmt="png"):
    if v.get("theme", "经典") == "经典":
        return classic(v, platform, watermark, fmt)
    source = history.background_file(v.get("_background"))
    if fmt == "svg":
        return pages.make_page(v, platform, watermark, fmt, source).result()
    with _RENDER_SLOTS:
        return pages.make_page(v, platform, watermark, "png", source).result()


def classic(v, platform, watermark, fmt):
    """Preserve older snapshots and exports made with the first layout engine."""
    cover = v["template"] == "封面"
    wx = platform == "微信"
    w, h = (1350, 600) if wx and cover else (1080, 920 if wx else 1440)
    accent = v["accent"]
    navy = "#152d45"
    bg = "#eef7f8"
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="100%" height="100%" fill="{bg}"/>'
    ]

    def rect(x, y, width, height, r, color):
        draw.rounded_rectangle((x, y, x + width, y + height), radius=r, fill=color)
        svg.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{r}" fill="{color}"/>')

    def put(x, y, text, size, color=navy, bold=False):
        draw.text((x, y), text, font=font(size, bold), fill=color, anchor="lt")
        svg.append(
            f'<text x="{x}" y="{y + size * 0.88}" font-family="Noto Sans CJK SC,Microsoft YaHei,sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{escape(text)}</text>'
        )

    def block(x, y, text, size, width, height, bold=False, color=navy):
        for n in range(size, 15, -2):
            f = font(n, bold)
            lines = [""]
            for ch in text:
                if ch == "\n" or f.getlength(lines[-1] + ch) > width:
                    lines.append("")
                if ch != "\n":
                    lines[-1] += ch
            if len(lines) * n * 1.45 <= height:
                break
        if len(lines) * n * 1.45 > height:
            raise ValueError("文字超出画布，请缩短内容")
        for i, s in enumerate(lines):
            if s.strip():
                put(x, y + round(i * n * 1.45), s, n, color, bold)

    rect(66, 62, 18, 40, 8, accent)
    put(104, 65, "AI 知识   /   " + v["kind"], 32, accent, True)
    if not wx:
        put(w - 152, 65, f"{v['position'] + 1:02}", 36, accent, True)
    if cover:
        block(
            66,
            162 if wx else 225,
            v["heading"],
            76 if wx else 96,
            812 if wx else 948,
            240 if wx else 446,
            True,
        )
        block(68, 422 if wx else 692, v["content"], 39, 755 if wx else 944, 95 if wx else 165, True, accent)
        x, y = (915, 113) if wx else (336, 880)
        if "_background" in v:
            source = history.background_file(v["_background"])
        else:
            with d.engine.connect() as c:
                b = d.one(c, d.backgrounds, asset=v["id"])
                source = history.background_file(b.get("filename")) if b else None
        if source:
            with Image.open(source, formats=["PNG"]) as layer:
                img.paste(layer.resize((345, 345)), (x, y))
            encoded = base64.b64encode(source.read_bytes()).decode()
            svg.append(
                f'<image x="{x}" y="{y}" width="345" height="345" href="data:image/png;base64,{encoded}"/>'
            )
        else:
            # Offset layers of an abstract processor with four terminals.
            for i, color in enumerate(["#bbdde5", "#80bec8", accent]):
                rect(x + i * 24, y + 72 - i * 28, 288, 245, 50, color)
            for i in range(3):
                for j in range(3):
                    rect(x + 108 + i * 64, y + 56 + j * 62, 38, 38, 12, "#ffffff" if i != j else "#87e2d8")
    else:
        block(66, 165, v["heading"], 64 if wx else 78, 948, 156 if wx else 294, True)
        layout = v["template"]
        if layout in ("对比", "时间线"):
            parts = v["content"].split("|")
            start = 350 if wx else 525
            slot = 960 // len(parts)
            height = h - start - 155
            if layout == "时间线":
                rect(66 + slot // 2, start + 45, 960 - slot, 6, 3, accent)
            for i, part in enumerate(parts):
                x = 66 + i * slot
                if layout == "时间线":
                    rect(x + slot // 2 - 32, start + 16, 64, 64, 32, accent)
                    put(x + slot // 2 - 17, start + 34, f"{i + 1:02}", 28, "#ffffff", True)
                    rect(x, start + 108, slot - 16, height - 108, 26, "#ffffff")
                    block(x + 26, start + 162, part, 40, slot - 68, height - 185, True)
                else:
                    rect(x, start, slot - 18, height, 28, "#ffffff")
                    rect(x + 36, start + 42, 86, 78, 25, navy if i == 0 else accent)
                    put(x + 63, start + 63, "AB"[i], 38, "#ffffff", True)
                    block(x + 36, start + 165, part, 44, slot - 92, height - 202, True)
        elif layout == "架构":
            parts = v["content"].split("|")
            top = 330 if wx else 510
            gap = (h - top - 145) // 3
            for i, part in enumerate(parts):
                x = 72 + i * 40
                y = top + gap * i
                rect(x, y, 1080 - 2 * x, gap - 15, 25, "#ffffff")
                rect(x + 16, y + 14, 104, gap - 44, 16, accent if i == 0 else navy)
                put(x + 35, y + (gap - 50) // 2, ["应用", "服务", "基础"][i], 32, "#ffffff", True)
                block(x + 155, y + 28, part, 45, 898 - 2 * x, gap - 60, True)
        elif layout == "流程":
            steps = v["content"].split("|")
            start = 338 if wx else 495
            gap = (h - start - 118) // len(steps)
            for i, s in enumerate(steps):
                top = start + gap * i
                if i:
                    rect(135, top - 42, 7, 50, 3, accent)
                rect(65, top, 950, gap - 29, 26, "#ffffff")
                rect(99, top + 20, 78, 78, 22, accent)
                put(118, top + 40, f"{i + 1:02}", 34, "#ffffff", True)
                block(211, top + 32, s, 46, 760, gap - 61, True)
        else:
            start = 332 if wx else 505
            rect(64, start, 952, h - start - 153, 36, "#ffffff")
            block(112, start + 57, v["content"], 50, 856, h - start - 245)
    rect(64, h - 105, w - 128, 2, 0, "#c9dfe5")
    size = 28
    while font(size).getlength(watermark) > w - 144:
        size -= 1
    if watermark:
        put(w - 68 - round(font(size).getlength(watermark)), h - 71, watermark, size, accent)
    if fmt == "svg":
        return ("".join(svg) + "</svg>").encode()
    out = BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
