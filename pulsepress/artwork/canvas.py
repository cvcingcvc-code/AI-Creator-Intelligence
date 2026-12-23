"""Render the same measured geometry in SVG or a high-resolution, antialiased PNG."""

import base64
import math
from html import escape
from io import BytesIO

from PIL import Image, ImageDraw

from .typography import font, length, typeset

THEMES = {
    "薄荷": ("#edf8f7", "#113245", "#ffffff", "#177b7e", "#4e7485"),
    "晴空": ("#edf4ff", "#132e52", "#ffffff", "#285ab5", "#51688c"),
    "米白": ("#fbf6ed", "#333443", "#fffefa", "#a24e2b", "#735d49"),
    "深蓝": ("#102a41", "#f1fafc", "#193a55", "#62dbd2", "#b4cbdc"),
}


def channels(hex_value):
    return tuple(bytes.fromhex(hex_value[1:]))


def blend(a, b, factor):
    return (
        "#" + bytes(round(x + (y - x) * factor) for x, y in zip(channels(a), channels(b), strict=True)).hex()
    )


def luminance(color):
    c = [byte / 255 for byte in channels(color)]
    v = [a / 12.92 if a <= 0.04045 else ((a + 0.055) / 1.055) ** 2.4 for a in c]
    return v[0] * 0.2126 + v[1] * 0.7152 + v[2] * 0.0722


def contrast(a, b):
    l1, l2 = sorted((luminance(a), luminance(b)))
    return (l2 + 0.05) / (l1 + 0.05)


class Palette:
    def __init__(self, theme, accent):
        self.background, self.ink, self.paper, base, self.muted = THEMES[theme]
        self.brand = accent or base
        for n in range(21):
            shade = blend(self.brand, self.ink, n / 20)
            if min(contrast(shade, bg) for bg in (self.background, self.paper)) >= 4.5:
                self.brand = shade
                break
        self.inverse = max(("#ffffff", "#0c1d2a"), key=lambda shade: contrast(self.brand, shade))
        self.light = blend(self.background, self.brand, 0.12)
        self.mid = blend(self.background, self.brand, 0.32)
        self.rule = blend(self.background, self.ink, 0.16)
        self.pop = blend(self.brand, "#9ae6c9" if theme != "米白" else "#ffcf87", 0.82)


class Canvas:
    def __init__(self, width, height, theme, accent, fmt):
        self.w, self.h = width, height
        self.p = Palette(theme, accent)
        self.scale = 2
        self.raster = fmt == "png"
        if self.raster:
            self.img = Image.new("RGB", (width * self.scale, height * self.scale), self.p.background)
            self.draw = ImageDraw.Draw(self.img)
        self.vector = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" lang="zh-CN">',
            f'<rect width="100%" height="100%" fill="{self.p.background}"/>',
        ]
        self.boxes = []

    def pt(self, x, y):
        return round(x * self.scale), round(y * self.scale)

    def rect(self, x, y, w, h, r, color, border=None, stroke=2):
        if self.raster:
            self.draw.rounded_rectangle(
                (self.pt(x, y), self.pt(x + w, y + h)),
                radius=round(r * self.scale),
                fill=color,
                outline=border,
                width=round(self.scale * stroke),
            )
        else:
            self.vector.append(
                f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r:g}" fill="{color or "none"}" stroke="{border or "none"}" stroke-width="{stroke:g}"/>'
            )

    def circle(self, x, y, r, color, border=None, stroke=2):
        if self.raster:
            self.draw.ellipse(
                (self.pt(x - r, y - r), self.pt(x + r, y + r)),
                fill=color,
                outline=border,
                width=round(self.scale * stroke),
            )
        else:
            self.vector.append(
                f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{color or "none"}" stroke="{border or "none"}" stroke-width="{stroke:g}"/>'
            )

    def path(self, points, color=None, stroke=3, fill=None):
        if self.raster:
            pts = [self.pt(x, y) for x, y in points]
            if fill:
                self.draw.polygon(pts, fill=fill)
            if color:
                self.draw.line(pts, color, max(1, round(self.scale * stroke)), joint="curve")
                for x, y in (points[0], points[-1]):
                    self.circle(x, y, stroke / 2, color)
        else:
            coords = " ".join(f"{x:g},{y:g}" for x, y in points)
            self.vector.append(
                f'<polyline points="{coords}" fill="{fill or "none"}" stroke="{color or "none"}" stroke-width="{stroke:g}" stroke-linecap="round" stroke-linejoin="round"/>'
            )

    def star(self, x, y, r, color):
        points = []
        for i in range(8):
            a = math.pi * i / 4
            d = r if i % 2 == 0 else r * 0.36
            points.append((x + math.cos(a) * d, y + math.sin(a) * d))
        self.path(points, fill=color)

    def text(self, value, box, size, *, tone=None, bold=False, **kwargs):
        color = tone or self.p.ink
        n, lines = typeset(value, box, size, bold=bold, **kwargs)
        left, top, w, h = box
        for x, y, s in lines:
            if self.raster:
                self.draw.text(self.pt(x, y), s, font=font(n * self.scale, bold), fill=color, anchor="ls")
            else:
                width = length(s, n, bold)
                self.vector.append(
                    f'<text x="{x:g}" y="{y:g}" font-family="Noto Sans CJK SC,Microsoft YaHei,PingFang SC,sans-serif" font-size="{n}" font-weight="{700 if bold else 400}" textLength="{width:.2f}" lengthAdjust="spacingAndGlyphs" fill="{color}">{escape(s)}</text>'
                )
            bounds = font(n, bold).getbbox(s, anchor="ls")
            area = (x + bounds[0], y + bounds[1], x + bounds[2], y + bounds[3])
            if not (
                0 <= left <= area[0] < area[2] <= left + w <= self.w
                and 0 <= top <= area[1] < area[3] <= top + h <= self.h
            ):
                raise ValueError("文字超出预留区域")
            self.boxes.append((area, n, s))
        return n

    def illustration(self, path, x, y, size):
        if self.raster:
            with Image.open(path, formats=["PNG"]) as img:
                self.img.paste(img.resize(self.pt(size, size), Image.Resampling.LANCZOS), self.pt(x, y))
        else:
            encoded = base64.b64encode(path.read_bytes()).decode()
            self.vector.append(
                f'<image x="{x}" y="{y}" width="{size}" height="{size}" href="data:image/png;base64,{encoded}"/>'
            )

    def result(self):
        if not self.raster:
            return ("".join(self.vector) + "</svg>").encode()
        out = BytesIO()
        self.img.resize((self.w, self.h), Image.Resampling.LANCZOS).save(out, format="PNG")
        return out.getvalue()
