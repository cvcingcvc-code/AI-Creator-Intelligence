"""Measured CJK typesetting for the exported raster and vector versions."""

import os
import re
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont


@lru_cache(48)
def font(size, bold=False):
    for p in [
        os.getenv("PULSE_FONT"),
        "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-" + ("Bold" if bold else "Regular") + ".ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ]:
        if p and Path(p).is_file():
            return ImageFont.truetype(p, size, index=2 if "NotoSansCJK" in p else 0)
    raise RuntimeError("请安装中文字体或设置 PULSE_FONT")


# Punctuation may share the line with a preceding or following character only.
NO_START = frozenset("，。！？、：；·…）》】〉」』〕”’％～,.!?;:)]}%°")
NO_END = frozenset("（《【〈「『〔“‘([{")
PHRASES = """
发布了 发布 说明 更新说明 更新 新增 新版 默认 选项 使用 运行 许可 参数 调整 请求 上限 任务 部署 限制 改动 版本 解析 导入 量化 标明 这个 知识库
为什么 提到 资料 里面 断行 记得 牢吗 练习 通勤 怎么样 怎么 如何 哪些 这么 那么 多少 几个 几件 什么 可以 需要 不是 后来 每次 自己 一个 两个 三个 没有 已经 还是 确认 为何
上下文 模型 工具 智能体 专家 权限 文件 自动 语音 最后 识别 复核 答案 预算 推理 发现 结果 高峰 成本 输入 输出 哪个
不会 不是 不能 怎么办 语义 判断 知识 游戏 信息 任务 读者 交给 记住 服务 学习 照片 给了 改了 同时
站在 门口 不动 数字 人数 计数 轨迹 判定 进入 离开 三点半 三点 实时 转写 尾字 最终 一句 便签 末尾 松开 声音
限流 重试 发布时间 库存 下个 上个 排不好 值班表 会议纪要 工具箱 做了 本地 拍照 多少人 文档 照片 识别 自己 感觉 知道 查询 找到 机器人 模拟器 环境 训练 时区 时间 场景 清晰 图片 同样 放大 手机 摄像头 网络 计算 相机 数据 小数点 杯子 转写 便签 宽带 包裹 电脑 断网 练会 抓取 桌子
""".split()
WORD = re.compile(
    r"(?:Claude Code|OpenAI Codex|Open WebUI|OpenAI Python|(?:Claude )?(?:Opus|Sonnet|Haiku) \d{1,2}\.\d{1,2}|\d{1,3}[MK] context)(?![a-zA-Z0-9_.])|"
    + "|".join(sorted(set(PHRASES), key=lambda s: (-len(s), s)))
    + r"|[a-zA-Z0-9]+(?:[._/+:–-][a-zA-Z0-9]+)*(?:[+#]+)?|.",
    re.UNICODE,
)
BREAK = "，。！？、：；,?!;"


@lru_cache(14000)
def length(text, size, bold):
    return font(size, bold).getlength(text)


def wrap(text, size, width, bold=False, *, balance=False, minimum=20):
    """Use measured token widths and a minimum-cost line break for each paragraph."""
    result = []
    for paragraph in text.split("\n"):
        words = []
        for token in WORD.findall(paragraph.strip()):
            # Only long unbreakable strings (URLs and identifiers) may split inside a word.
            if len(token) > 1 and length(token, minimum, bold) > width:
                words.extend(token)
            else:
                words.append(token)
        count = len(words)
        if not count:
            result.append("")
            continue
        widths = [length(s, size, bold) for s in words]
        cost = [float("inf")] * count + [0.0]
        end = [None] * count
        for i in range(count - 1, -1, -1):
            if i and (words[i][0] in NO_START or words[i] == " "):
                continue
            occupied = 0
            for j in range(i, count):
                occupied += widths[j]
                if occupied > width:
                    break
                if words[j][-1] in NO_END or words[j] == " ":
                    continue
                next_i = j + 1
                while next_i < count and words[next_i] == " ":
                    next_i += 1
                if cost[next_i] == float("inf"):
                    continue
                # Balance the title, favour a natural pause over stranded particles.
                last = next_i == count
                slack = 1 - occupied / width
                penalty = 1 + slack * slack * (3 if balance else (0.15 if last else 1))
                if not last and words[j][-1] in BREAK:
                    penalty -= 0.28
                if not last and words[j] in (
                    "把",
                    "在",
                    "跟",
                    "和",
                    "有",
                    "的",
                    "让",
                    "为",
                    "一",
                    "更",
                    "还",
                    "比",
                    "从",
                    "给",
                    "到",
                    "被",
                    "会",
                    "没",
                    "不",
                    "就",
                    "却",
                    "只",
                    "跟着",
                ):
                    penalty += 0.18
                if last and i and (occupied < 2.1 * size or j == i):
                    penalty += 3
                if penalty + cost[next_i] < cost[i]:
                    cost[i] = penalty + cost[next_i]
                    end[i] = next_i
        pos = 0
        while pos < count:
            stop = end[pos]
            if stop is None:
                return None
            line = "".join(words[pos:stop]).strip()
            if line and (line[0] in NO_START or line[-1] in NO_END):
                return None
            if line and length(line, size, bold) > width + 0.2:
                return None
            result.append(line)
            pos = stop
    return result


def typeset(
    text,
    box,
    maximum,
    *,
    minimum=24,
    bold=False,
    leading=1.35,
    align="left",
    vertical="center",
    balance=False,
    headline=False,
):
    """Return (size, [(x,baseline_y,text)]) only when all glyphs fit the assigned box."""
    left, top, width, height = box
    value = text.strip()
    if not value:
        raise ValueError("图片文字不能为空")
    if value.count("\n") + 1 > height // minimum or len(value) > 600:
        raise ValueError("内容超出版面，请减少换行或缩短文字")

    def layout(n):
        face = font(n, bold)
        lines = wrap(value, n, width, bold, balance=balance, minimum=minimum)
        if not lines:
            return
        step = round(n * leading)
        if (len(lines) - 1) * step + n > height:
            return
        boxes = [face.getbbox(s or "中", anchor="ls") for s in lines]
        ymin = min(b[1] for b in boxes)
        ymax = max(b[3] for b in boxes)
        full = (len(lines) - 1) * step + ymax - ymin
        if full > height or len(lines) > 1 and ymax - ymin > step:
            return
        y = (
            top
            - ymin
            + (0 if vertical == "top" else height - full if vertical == "bottom" else (height - full) // 2)
        )
        positions = []
        for i, (line, (x1, _y1, x2, _y2)) in enumerate(zip(lines, boxes, strict=True)):
            if x2 - x1 > width:
                return
            x = left - x1
            if align == "right":
                x += width - x2 + x1
            elif align == "center":
                x += (width - x2 + x1) // 2
            if line:
                positions.append((x, y + i * step, line))
        return n, positions

    low, high = minimum, maximum
    best = layout(maximum)
    if best:
        low = maximum
    while low < high:
        mid = (low + high) // 2
        proposal = layout(mid)
        if proposal:
            low = mid + 1
            best = proposal
        else:
            high = mid
    if not best:
        raise ValueError("图片文字放不下，请缩短内容、检查标点或换一种版式")
    if not headline or "\n" in value or len(best[1]) < 2:
        return best

    # For a short heading trade up to a tenth of the type size for a clause
    # boundary, provided the new layout still uses at most as many lines.
    def pauses(lines):
        return sum(s[-1] in BREAK for _, _, s in lines[:-1])

    count = pauses(best[1])
    if count < len(best[1]) - 1 and any(ch in BREAK for ch in value[:-1]):
        largest = best[0]
        for size in range(largest - 1, max(minimum, round(largest * 0.9)) - 1, -1):
            candidate = layout(size)
            if not candidate or len(candidate[1]) > len(best[1]):
                continue
            score = pauses(candidate[1])
            if score > count or (score == count and len(candidate[1]) < len(best[1])):
                best, count = candidate, score
                if count == len(best[1]) - 1:
                    break
    return best
