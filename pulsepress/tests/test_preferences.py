"""Private-reference and reversible preference checks. Every reference is synthetic."""

import base64
import io
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from testing import Isolated, sample_draft

import db as d
import editorial
import visuals
import writing
from main import app
from writing import preferences as pref
from writing import production


class Style(Isolated):
    def setUp(self):
        super().setUp()
        self.api = TestClient(app, headers={"X-Pulse": "1"})
        self.original = "收藏夹还能这样用？\n如何找回昨天的笔记？\n怎么保存旧文件？\n哪一句最重要？"

    def post(self, path="", status=200, **data):
        res = self.api.post("/api/style" + path, json=data)
        self.assertEqual(status, res.status_code, res.content[:220])
        return res.json()

    def titles(self, **kw):
        sample = dict(name="四条测试标题", content=self.original, kind="标题", platform="微信") | kw
        sid = self.post(**sample)["id"]
        return sid, sample | dict(enabled=True, rev=1)

    def rule(self, platform="微信", rev=0, **options):
        return self.post("/rules/" + platform, rev=rev, choices=options)

    def test_statistics_platform_scope_history_and_restore(self):
        sid, data = self.titles()
        self.assertEqual(sid, 1)
        self.assertEqual(self.post("/rules/小红书/detail")["stats"]["samples"], 0)
        wx = self.post("/rules/微信/detail")
        self.assertEqual((wx["stats"]["titles"], wx["stats"]["questions"]), (4, 4))
        for p in ("state", "style"):
            self.assertNotIn("收藏夹", self.api.get("/api/" + p).text)
        self.post("/sample/1", **data | dict(content="新标题", enabled=False))
        self.post("/sample/1", 409, **data)
        self.assertEqual(self.post("/rules/微信/detail")["stats"]["samples"], 0)
        old = self.post("/sample/1/detail?target=1")
        self.assertEqual(old["data"]["content"], self.original)
        self.assertEqual(old["rev"], 2)
        self.post("/sample/1/restore", rev=2, target=1)
        current = self.post("/sample/1/detail")
        self.assertEqual(current["data"]["content"], self.original)
        self.assertEqual([v["rev"] for v in current["history"]], [3, 2, 1])
        self.assertTrue(current["data"]["enabled"])
        self.assertEqual(current["data"]["prefs"]["问句数"], 4)
        self.assertEqual(self.post("/rules/微信/detail")["stats"]["samples"], 1)

    def test_legacy_first_change_and_viewer(self):
        with d.engine.begin() as c:
            d.add(
                c, d.styles, name="旧稿", content=self.original, prefs={"平均句长": 12, "秘密": self.original}
            )
        self.assertNotIn("收藏夹", self.api.get("/api/state").text)
        self.post(
            "/sample/1", rev=1, name="改过", content="新稿", kind="文章", platform="小红书", enabled=True
        )
        self.post("/sample/1/restore", rev=2, target=1)
        self.assertEqual(self.post("/sample/1/detail")["data"]["content"], self.original)
        with patch.dict(
            os.environ, PULSE_PASSWORD=secrets.token_hex(9), PULSE_VIEWER_PASSWORD=secrets.token_hex(9)
        ):
            auth = ("viewer", os.environ["PULSE_VIEWER_PASSWORD"])
            self.assertNotIn("收藏夹", self.api.get("/api/style", auth=auth).text)
            self.assertEqual(self.api.post("/api/style/sample/1/detail", json={}, auth=auth).status_code, 403)
            self.assertEqual(
                self.api.post("/api/style/rules/微信/detail", json={}, auth=auth).status_code, 403
            )

    def test_concurrent_edits_and_input_validation(self):
        sid, data = self.titles()

        def change(i):
            return self.api.post("/api/style/sample/1", json=data | dict(name=str(i))).status_code

        with ThreadPoolExecutor(2) as ex:
            self.assertEqual(sorted(ex.map(change, [1, 2])), [200, 409])
        self.post("", 422, name="测试", content=" \n ")
        self.post("/sample/1", 400, **data | dict(rev=2, kind="图片"))
        self.post("/sample/1/restore", 400, rev=2, target=2)
        self.post("/rules/微信", 422, rev=0, choices=dict(theme="外部主题"))
        self.post("/rules/微信", 422, rev=0, choices=dict(accent="url(https://example.com)"))
        self.post("/rules/微信", 422, rev=0, choices=dict(guide="x" * 481))

    def test_local_preview_apply_freeze_and_revert(self):
        self.titles(content="认清一张小票\n三种票据\n试一试\n别漏看这件事")
        for i in range(2):
            self.post(name=f"自拟段落{i}", content="# 练习\n\n你试过吗？\n换一个条件。", kind="文章")
        opts = dict(
            title="跟随参考",
            length="短标题",
            paragraph="跟随参考",
            theme="深蓝",
            accent="#122233",
            guide="仅作测试的偏好",
        )
        with patch("models._send") as send:
            view = self.post("/rules/微信/preview", rev=0, choices=opts)
            self.assertTrue(view["applied"]["title_changed"])
            self.assertGreater(view["applied"]["splits"], 0)
            self.assertNotEqual(view["applied"]["accent"], opts["accent"])
            self.assertEqual(view["applied"]["paragraph"], "一句一段")
            self.assertNotIn("仅作测试", str(view))
            self.assertTrue(base64.b64decode(view["preview"].split(",")[1]).startswith(b"\x89PNG"))
            with d.engine.connect() as c:
                for t in (d.articles, d.usage, d.style_rules):
                    self.assertIsNone(d.one(c, t))
            self.rule(**opts)
            self.post("/rules/微信", 409, rev=0, choices=dict(theme="晴空"))
            aid = sample_draft(self, pictures=False)
            self.post("/rules/微信/restore", rev=1, target=0)
            visuals.generate(aid)
            xhs = editorial.write(1, "小红书")
            visuals.generate(xhs)
            send.assert_not_called()
        article = self.api.get("/api/article/1").json()
        self.assertNotIn("仅作测试", str(article))
        self.assertEqual(article["article"]["title"], view["example"]["title"])
        self.assertEqual({v["theme"] for v in article["assets"]}, {"深蓝"})
        self.assertEqual({v["accent"] for v in article["assets"]}, {view["applied"]["accent"]})
        ctx = article["generation"]["context"]
        self.assertEqual(ctx["style"]["rev"], 1)
        self.assertEqual(article["article"]["body"].count(ctx["fact"]), 1)
        xdata = self.api.get("/api/article/2").json()
        self.assertEqual({v["theme"] for v in xdata["assets"]}, {"薄荷"})
        self.assertEqual(xdata["generation"]["context"]["style"]["rev"], 0)
        self.assertEqual(self.post("/rules/微信/detail")["current"]["rev"], 2)
        self.post("/rules/微信/restore", rev=2, target=1)
        self.assertEqual(self.post("/rules/微信/detail")["current"]["choices"]["guide"], opts["guide"])
        self.assertEqual(self.api.get("/api/article/1").json()["article"], article["article"])

    def test_no_private_samples_sent_to_model(self):
        self.titles()
        self.rule(guide="给没有基础的读者", stats=False)
        with d.engine.begin() as c:
            d.put(c, d.settings, dict(name="config"), value=d.config(c) | dict(tokens=60000))
        with (
            patch.dict(
                os.environ,
                PULSE_ENABLE_LOCAL="1",
                TEXT_MODEL="demo",
                TEXT_PROVIDER="local",
                TEXT_BASE_URL="http://127.0.0.1:11111/v1",
            ),
            patch("models._send", return_value={}) as send,
        ):
            sample_draft(self, pictures=False)
            prompt = str(send.call_args)
            self.assertIn("给没有基础的读者", prompt)
            self.assertNotIn("收藏夹", prompt)
            self.assertNotIn("四条测试标题", prompt)
            self.assertNotIn("疑问标题数", prompt)
            self.assertEqual(send.call_count, 1)
        with d.engine.connect() as c:
            src = production.origin(c, d.one(c, d.articles))
            self.assertEqual(src["context"]["style_count"], 0)

    def test_image_metadata_readback_and_edit(self):
        buf = io.BytesIO()
        im = Image.new("RGB", (800, 600), "#22aa99")
        im.save(buf, format="PNG")
        post = self.api.post(
            "/api/style/image", params={"name": "示例色块", "platform": "微信"}, content=buf.getvalue()
        )
        self.assertEqual(post.status_code, 200)
        original = self.post("/sample/1/detail")["data"]
        self.assertNotIn("content", original)
        self.assertIn("#22aa99", original["prefs"]["配色"])
        self.assertTrue(original["preview"].startswith("data:image/png"))
        self.assertNotIn("#22aa99", self.post("/rules/小红书/detail")["stats"]["palette"])
        self.assertIn("#22aa99", self.post("/rules/微信/detail")["stats"]["palette"])
        changes = dict(name="不再使用", platform="通用", enabled=False, kind="图片", rev=1)
        self.post("/sample/1", 400, content="../test", **changes)
        self.post("/sample/1", **changes)
        self.assertNotIn("#22aa99", self.post("/rules/微信/detail")["stats"]["palette"])
        self.assertEqual(self.api.post("/api/style/image", content=b"invalid").status_code, 400)

    def test_all_styled_lessons_preserve_content(self):
        for lesson in writing.library().values():
            for platform in ("微信", "小红书"):
                t = lesson.wx if platform == "微信" else lesson.xhs
                f = dict(title=t[0], titles=t, body=lesson.essay if platform == "微信" else lesson.note)
                for mode in ("保持原段", "短段落", "一句一段"):
                    result, info = pref.apply(
                        f, dict(title="陈述优先", length="短标题", platform=platform, paragraph=mode)
                    )
                    self.assertEqual(result["body"].replace("\n", ""), f["body"].replace("\n", ""))
                    self.assertEqual(set(result["titles"]), set(f["titles"]))
                    self.assertEqual(result["title"], info["recommended"])
