"""Original, scalable topic drawings. No data points in these icons encode metrics."""

MOTIFS = {
    "材料": {"context", "guide_study", "ocr", "tokens", "structure"},
    "连接": {"mcp", "tools", "workflow", "experts", "roles", "graph", "routing", "trace"},
    "声音": {"speech", "turns", "diarization", "streaming"},
    "检索": {"retrieval", "index"},
    "算力": {"local", "quantization", "serving", "adapter", "paging"},
    "时间": {"reasoning", "limits", "budget"},
    "检查": {"evaluation", "guide_claim", "permissions", "reflection"},
    "命令": {"shell"},
    "画面": {"vision"},
    "机器人": {"simulation"},
    "像素": {"pixels"},
    "镜头": {"edge"},
    "轨迹": {"crossing"},
    "对话": {"waiting"},
}


def motif_for(key):
    return next((title for title, keys in MOTIFS.items() if key in keys), "材料")


def draw(canvas, kind, x, y, width):
    """Draw in a local 440 x 360 coordinate space."""
    scale = width / 440
    p = canvas.p
    ink, brand, base, card, pop = p.ink, p.brand, p.light, p.paper, p.pop

    def box(a, b, w, h, r, c, stroke=None, lw=4):
        canvas.rect(x + scale * a, y + scale * b, w * scale, h * scale, r * scale, c, stroke, lw * scale)

    def dot(a, b, r, c, stroke=None, lw=4):
        canvas.circle(x + scale * a, y + scale * b, r * scale, c, stroke, lw * scale)

    def path(points, c=ink, lw=6, fill=None):
        canvas.path([(x + scale * a, y + scale * b) for a, b in points], c, lw * scale, fill)

    def star(a, b, r, c=brand):
        canvas.star(x + scale * a, y + scale * b, r * scale, c)

    def tick(a, b, c=ink):
        path([(a - 25, b), (a - 6, b + 19), (a + 28, b - 19)], c, 11)

    def glass(a, b):
        path([(a + 39, b + 41), (a + 93, b + 95)], ink, 25)
        path([(a + 65, b + 67), (a + 93, b + 95)], brand, 25)
        dot(a, b, 68, card, ink, 10)
        dot(a, b, 49, base)
        star(a, b, 33)

    def window(a, b, w, h, back):
        box(a + 13, b + 14, w, h, 22, p.mid)
        box(a, b, w, h, 22, back, ink, 5)
        path([(a + 2, b + 51), (a + w - 2, b + 51)], ink, 4)
        for i, color in enumerate([brand, p.mid, pop]):
            dot(a + 28 + i * 23, b + 26, 6, color)

    if kind == "材料":
        box(124, 28, 230, 258, 22, p.mid, brand)
        box(86, 54, 230, 258, 22, card, brand)
        box(53, 82, 232, 255, 22, card, ink, 6)
        box(80, 114, 52, 49, 9, brand)
        box(148, 120, 104, 12, 6, ink)
        box(148, 143, 67, 12, 6, p.mid)
        for i, line in enumerate((161, 124, 157, 107)):
            box(80, 191 + 29 * i, line, 10, 5, brand if i == 1 else p.mid)
        glass(278, 217)
        star(381, 91, 25)
    elif kind == "检索":
        box(32, 49, 340, 248, 23, card, ink, 5)
        pts = [(77, 237), (158, 181), (112, 113), (219, 94), (298, 127), (243, 222), (303, 248)]
        for group in ((0, 1, 2, 3, 4, 5, 1, 3), (0, 2), (6, 5)):
            path([pts[i] for i in group], p.mid, 4)
        for i, (a, b) in enumerate(pts):
            dot(a, b, 13, brand if i in (1, 4, 3) else pop, brand, 3)
        glass(286, 222)
        star(378, 47, 25)
    elif kind == "连接":
        for i, b in enumerate((66, 180, 294)):
            path([(98, 180), (193, 180), (250, b), (312, b)], brand if i != 1 else p.mid, 9)
            box(287, b - 41, 104, 82, 22, brand if i != 1 else card, ink, 4)
            for j in range(2):
                box(311, b - 14 + j * 21, 55 - 16 * j, 8, 4, p.inverse if i != 1 else p.mid)
        box(24, 127, 108, 106, 31, card, ink, 6)
        dot(78, 180, 31, brand)
        star(78, 180, 19, p.inverse)
        dot(193, 180, 18, pop, ink)
        dot(246, 73, 8, ink)
        dot(246, 288, 8, ink)
        star(107, 62, 27)
    elif kind == "声音":
        box(47, 88, 355, 204, 46, p.mid)
        box(34, 71, 355, 204, 46, card, ink, 6)
        path([(86, 275), (86, 323), (151, 275)], ink, 6, card)
        for i, h in enumerate([15, 60, 105, 48, 74, 125, 85, 40, 60, 103, 52, 20]):
            box(67 + i * 25, 173 - h / 2, 13, h, 7, brand if i < 7 else p.mid)
        star(368, 67, 36)
        star(319, 32, 13, ink)
    elif kind == "算力":
        for i in range(5):
            a = 129 + i * 45
            for x1, x2 in ((38, 108), (321, 392)):
                path([(x1, a - 39), (x2, a - 39)], brand, 10)
            path([(a, 28), (a, 100)], brand, 10)
            path([(a, 260), (a, 332)], brand, 10)
        box(94, 56, 252, 250, 40, p.mid)
        box(84, 45, 252, 250, 40, card, ink, 6)
        box(113, 74, 194, 193, 24, brand)
        for i in range(3):
            for j in range(3):
                box(141 + i * 49, 103 + 49 * j, 39, 39, 9, p.inverse if i <= j else pop)
        star(358, 72, 31, ink)
    elif kind == "时间":
        box(194, 17, 76, 35, 14, ink)
        box(211, 36, 42, 38, 8, ink)
        dot(230, 194, 140, p.mid)
        dot(220, 185, 140, card, ink, 6)
        dot(220, 185, 118, base)
        path([(220, 73), (220, 185), (320, 121), (291, 95), (258, 80), (220, 73)], None, 0, pop)
        path([(220, 93), (220, 185), (290, 232)], ink, 11)
        dot(220, 185, 14, brand)
        for i, a in enumerate((88, 65, 35)):
            box(a, 169 + i * 35, 100 - i * 16, 10, 5, brand)
        star(370, 76, 28)
    elif kind == "命令":
        window(34, 56, 350, 234, card)
        path([(82, 156), (122, 195), (82, 234)], brand, 13)
        box(143, 224, 102, 12, 6, ink)
        dot(344, 261, 60, brand, ink, 5)
        tick(344, 261, p.inverse)
        star(319, 46, 25)
    elif kind == "机器人":
        # Tabletop training scene with a gripper, joints and an empty cup.
        path([(33, 301), (408, 301)], ink, 6)
        box(54, 249, 130, 50, 14, card, ink, 6)
        box(78, 223, 82, 46, 15, brand, ink, 6)
        for color, weight in ((ink, 59), (p.mid, 46)):
            path([(119, 222), (78, 116), (209, 51), (316, 119)], color, weight)
        for a, b in [(119, 222), (78, 116), (209, 51), (316, 119)]:
            dot(a, b, 29, card, ink, 6)
            dot(a, b, 12, brand)
        path([(316, 148), (316, 171)], ink, 11)
        path([(263, 231), (263, 186), (286, 169), (346, 169), (369, 186), (369, 231)], ink, 11)
        path([(275, 206), (287, 296), (345, 296), (357, 206), (275, 206)], ink, 5, brand)
        box(271, 202, 90, 15, 6, card, ink, 4)
        star(315, 252, 18, p.inverse)
        star(382, 75, 26)
    elif kind == "像素":
        box(85, 54, 272, 262, 22, p.mid)
        box(66, 36, 272, 262, 22, card, ink, 6)
        for i in range(5):
            for j in range(5):
                accent = (i in (0, 4) and j != 0) or (i in (1, 2, 3) and j in (0, 2))
                box(90 + i * 43, 63 + j * 43, 38, 38, 5, brand if accent else base)
        dot(295, 213, 14, pop, ink, 4)
        glass(299, 222)
        star(379, 70, 25)
    elif kind == "镜头":
        box(52, 112, 341, 185, 42, p.mid)
        box(38, 98, 341, 185, 42, card, ink, 6)
        box(58, 119, 299, 143, 29, brand, ink, 4)
        dot(207, 190, 100, card, ink, 7)
        dot(207, 190, 76, base, brand, 5)
        dot(207, 190, 49, ink)
        dot(227, 174, 20, p.inverse)
        dot(183, 205, 11, pop)
        dot(318, 148, 10, pop, ink, 3)
        for offset in (0, 24):
            path([(327 - offset, 68), (346, 72 + offset), (365, 88 + offset)], brand, 7)
        star(85, 64, 26)
    elif kind == "轨迹":
        window(26, 36, 372, 269, card)
        # An observation crosses the marked segment, then travels to the right.
        box(55, 111, 314, 170, 19, base)
        for start in (115, 148, 181, 214, 247):
            path([(214, start), (214, start + 17)], ink, 5)
        points = [(82, 245), (149, 196), (214, 189), (276, 158), (321, 159)]
        path(points, brand, 9)
        for a, b in points[:-1]:
            dot(a, b, 12, card, brand, 5)
        dot(214, 189, 15, pop, ink, 4)
        path([(309, 134), (337, 159), (309, 184)], brand, 10)
        dot(349, 268, 47, brand, ink, 5)
        tick(349, 268, p.inverse)
    elif kind == "画面":
        window(29, 50, 350, 240, card)
        box(53, 122, 300, 144, 13, base)
        dot(256, 157, 21, pop)
        path(
            [(55, 248), (140, 145), (245, 258), (310, 191), (351, 245), (351, 266), (55, 266)], None, 0, brand
        )
        box(85, 121, 142, 144, 5, None, ink, 3)
        for a, b in [(85, 121), (227, 121), (85, 265), (227, 265)]:
            box(a - 7, b - 7, 14, 14, 3, card, ink, 3)
        star(367, 88, 32)
    elif kind == "对话":
        box(37, 43, 286, 170, 37, brand, ink, 5)
        for i in range(3):
            dot(101 + i * 48, 109, 12, p.inverse)
        box(131, 150, 260, 146, 35, card, ink, 5)
        path([(275, 296), (338, 336), (338, 296)], ink, 5, card)
        box(177, 197, 160, 11, 5, p.mid)
        box(177, 233, 85, 11, 5, brand)
        star(361, 73, 27)
    else:
        box(93, 51, 235, 266, 24, p.mid)
        box(80, 38, 235, 266, 24, card, ink, 5)
        box(142, 22, 113, 41, 11, brand)
        for i in range(3):
            b = 111 + i * 61
            box(111, b - 16, 34, 34, 8, base, brand, 3)
            path([(119, b), (126, b + 7), (138, b - 8)], brand, 4)
            box(164, b - 6, 110 - i * 15, 12, 6, p.mid)
        dot(313, 251, 72, brand, ink, 5)
        tick(313, 251, p.inverse)
        star(361, 87, 23)
