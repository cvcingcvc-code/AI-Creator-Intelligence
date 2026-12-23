"""Measure real layout boundaries on all lessons with clearly synthetic event labels."""

import unittest
from itertools import combinations
from xml.etree.ElementTree import fromstring

from testing import Isolated, sample_draft

import db as d
import visuals
import writing
from artwork import icons
from artwork.canvas import THEMES, Palette, contrast
from artwork.pages import make_page
from artwork.typography import NO_END, NO_START, typeset


class Plates(unittest.TestCase):
    def assert_layout(self, page):
        svg = fromstring(page.result())
        self.assertEqual(int(svg.attrib["width"]), page.w)
        self.assertEqual(int(svg.attrib["height"]), page.h)
        for box, size, s in page.boxes:
            self.assertGreaterEqual(size, 20)
            self.assertNotIn(s[0], NO_START)
            self.assertNotIn(s[-1], NO_END)
            self.assertGreaterEqual(min(box), 0)
        for (a, _, s), (b, _, t) in combinations(page.boxes, 2):
            self.assertTrue(a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3], (s, t, a, b))

    def test_all_lessons_and_platforms(self):
        for i, lesson in enumerate(writing.library().values()):
            ref = dict(
                name="演示发布主体",
                channel="项目发布",
                title="示例",
                excerpt=next(iter(lesson.terms), ""),
                version="v1.2.3-beta.10",
                published="2026-01-02",
            )
            event = {"analysis": {"steps": lesson.flow, "check": lesson.check}}
            k = dict(
                concept=lesson.concept, explanation=lesson.why, sample=lesson.example, caution=lesson.risk
            )
            theme = list(THEMES)[i % len(THEMES)]
            for platform in ("微信", "小红书"):
                article = dict(platform=platform, title=(lesson.wx if platform == "微信" else lesson.xhs)[0])
                items, motif = visuals.plan(article, event, k, ref)
                self.assertIn(motif, icons.MOTIFS)
                self.assertEqual(len(items), 2 if platform == "微信" else 7)
                for position, (kind, heading, content, template) in enumerate(items):
                    with self.subTest(lesson=lesson.key, kind=kind, platform=platform):
                        item = dict(
                            position=position,
                            kind=kind,
                            heading=heading,
                            content=content,
                            template=template,
                            theme=theme,
                            accent=THEMES[theme][3],
                            motif=motif,
                            _total=len(items),
                        )
                        page = make_page(item, platform, "小北的AI实验室", "svg")
                        self.assert_layout(page)
                        self.assertIn("小北的AI实验室", page.result().decode())

    def test_all_alternate_titles_fit_actual_cover_boxes(self):
        for topic in writing.library().values():
            for platform, titles in [("微信", topic.wx), ("小红书", topic.xhs)]:
                for title in titles[1:]:
                    with self.subTest(lesson=topic.key, title=title):
                        cover = dict(
                            position=0,
                            kind="封面",
                            template="封面",
                            heading=title,
                            content=topic.concept,
                            theme="薄荷",
                            accent="#16795c",
                            motif=icons.motif_for(topic.key),
                        )
                        page = make_page(cover, platform, "小北的AI实验室", "svg")
                        self.assert_layout(page)
                        printed = "".join(s for _, _, s in page.boxes).replace(" ", "")
                        self.assertIn(title.replace(" ", ""), printed)

    def test_cover_prefers_breaks_at_clauses_and_keeps_manual_lines(self):
        box = (71, 137, 768, 231)
        options = dict(minimum=30, bold=True, leading=1.25, balance=True, headline=True)
        for first, second in [
            ("同一个人站在门口不动，", "AI 会把他算几次？"),
            ("语音说的是三点半，", "AI 怎么只记住了三点？"),
            ("AI 任务跑到一半被限流，", "点重试前先看什么？"),
        ]:
            size, lines = typeset(first + second, box, 80, **options)
            self.assertGreaterEqual(size, 58)
            self.assertEqual([s for x, y, s in lines], [first, second])
        custom = "主动选择换行\n下一行，保留"
        self.assertEqual([s for _, _, s in typeset(custom, box, 80, **options)[1]], custom.splitlines())
        single = typeset("看到数字了吗？", box, 80, **options)
        self.assertEqual(single[0], 80)
        self.assertEqual(len(single[1]), 1)

    def test_mixed_width_breaks_and_escape(self):
        for title in [
            "这个窗口能记住几件事？",
            "一个汉字是几个Token？",
            "记录里为什么会有 v1.2.93？",
            "多份“上下文材料”到底怎么选？",
            "Claude Code 发布了 v2.1.354。",
        ]:
            size, lines = typeset(title, (0, 0, 756, 234), 80, balance=True, bold=True)
            display = [line[-1] for line in lines]
            self.assertEqual(title.replace(" ", ""), "".join(display).replace(" ", ""))
            self.assertTrue(all(s[0] not in NO_START and s[-1] not in NO_END for s in display))
            for token in ("v1.2.93", "为什么", "Token", "Claude Code", "发布了", "v2.1.354"):
                if token in title:
                    self.assertTrue(any(token in line for line in display))
            self.assertGreaterEqual(size, 45)
        with self.assertRaises(ValueError):
            typeset("排不下\n" * 90, (0, 0, 100, 150), 40)
        for theme in THEMES:
            for accent in ("#ff0033", "#ffffff", "#000000", "#ffff00", "#124466"):
                p = Palette(theme, accent)
                for color in (p.background, p.paper, p.inverse):
                    self.assertGreaterEqual(contrast(color, p.brand), 4.5)
            for template in ("时间线", "架构", "流程", "对比", "知识", "封面"):
                for platform in ("微信", "小红书"):
                    with self.subTest(theme=theme, template=template, platform=platform):
                        content = {"对比": "甲方案|乙方案", "知识": "正文", "封面": "AI 知识"}.get(
                            template, "导入材料|检查步骤|人工确认"
                        )
                        item = dict(
                            position=0,
                            kind="封面" if template == "封面" else "原理图",
                            heading="AI 和 <svg> & '内容' 如何排版？",
                            content=content,
                            template=template,
                            theme=theme,
                            accent=THEMES[theme][3],
                            motif="算力",
                        )
                        page = make_page(item, platform, "北" * 30, "svg")
                        self.assert_layout(page)
                        self.assertNotIn("<svg>", page.result().decode())


class PaletteEdits(Isolated):
    def test_group_restore_and_rollback(self):
        from fastapi.testclient import TestClient

        from main import app

        sample_draft(self, "小红书")
        client = TestClient(app, headers={"X-Pulse": "1"})
        a = client.get("/api/article/1").json()
        v = a["assets"][0]
        payload = {k: v[k] for k in ("heading", "content", "accent", "template")} | dict(
            rev=1, sync_theme=True, theme="米白", motif="命令"
        )
        for bad in [{"theme": "不存在"}, {"motif": "<>"}, {"heading": "空\n" * 44}]:
            self.assertEqual(client.post("/api/image/1", json=payload | bad).status_code, 400)
        self.assertEqual(client.get("/api/article/1").json()["assets"], a["assets"])
        self.assertEqual(client.post("/api/image/1", json=payload).json()["rev"], 2)
        current = client.get("/api/article/1").json()
        self.assertTrue(all(row["theme"] == "米白" for row in current["assets"]))
        self.assertEqual(current["assets"][0]["motif"], "命令")
        self.assertEqual(current["assets"][2]["motif"], a["assets"][2]["motif"])
        self.assertEqual(
            client.post("/api/article/1/restore", json={"rev": 2, "mode": "配图", "target": 1}).json()["rev"],
            3,
        )
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.editions)), 3)
            self.assertEqual(len(d.rows(c, d.visual_styles)), 7)
        self.assertTrue(all(row["theme"] == "薄荷" for row in client.get("/api/article/1").json()["assets"]))
