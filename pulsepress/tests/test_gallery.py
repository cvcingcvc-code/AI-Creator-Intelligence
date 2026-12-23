"""Local synthetic drafts. No external model or publication."""

import io
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient
from PIL import Image
from testing import Isolated, sample_draft

import backup
import db as d
import draft_history as history
import editorial
import visuals
from main import app


class Gallery(Isolated):
    def setUp(self):
        super().setUp()
        sample_draft(self)
        self.api = TestClient(app, headers={"X-Pulse": "1"})
        self.first = self.read()
        self.cover = self.first["assets"][0]
        self.pic = {k: self.cover[k] for k in ("heading", "content", "accent", "template")} | {"rev": 1}
        self.draft = {
            k: self.first["article"][k] for k in ("title", "intro", "body", "tags", "comment", "rev")
        }

    def read(self, path="article/1"):
        r = self.api.get("/api/" + path)
        self.assertEqual(200, r.status_code)
        return r.json()

    def png(self, path="image/1.png"):
        r = self.api.get("/api/" + path)
        self.assertEqual(200, r.status_code)
        self.assertEqual(r.headers["content-type"], "image/png")
        return r.content

    def post(self, path, data, code=200):
        r = self.api.post("/api/" + path, json=data)
        self.assertEqual(code, r.status_code, r.content[:180])
        return r.json()

    def test_preview_restore_and_revoked_approval(self):
        original = self.png()
        updated = self.pic | {"heading": "窗口是一个抽屉吗？", "accent": "#784111"}
        preview = self.api.post("/api/image/1/preview", json=updated)
        self.assertEqual(200, preview.status_code)
        self.assertNotEqual(original, preview.content)
        self.assertEqual(self.read()["article"], self.first["article"])
        self.assertEqual(self.post("image/1", self.pic)["rev"], 1)
        self.assertEqual(self.post("image/1", updated)["rev"], 2)
        self.assertEqual(self.png(), preview.content)
        self.assertEqual(original, self.png("article/1/versions/1/image/1.png"))
        self.assertEqual(self.read("article/1/versions/1")["choices"], ["配图"])
        self.assertEqual(self.post("article/1", self.draft | dict(title="不同的标题", rev=2))["rev"], 3)
        diff = self.read("article/1/versions/1")
        self.assertEqual(diff["choices"], list(history.MODES))
        self.assertEqual(diff["text"][0]["label"], "标题")
        self.assertEqual(diff["assets"][0]["changes"], ["图上标题", "配色"])
        with d.engine.begin() as c:
            d.edit(c, d.articles, 1, state="待手动发布", fact_check="已核验")
            d.add(c, d.distribution, article=1, rev=3, channel="手动", status="待手动发布")
        self.assertEqual(self.post("article/1/restore", dict(rev=3, target=1, mode="图文"))["rev"], 4)
        current = self.read()
        self.assertEqual(self.png(), original)
        self.assertEqual(current["article"]["title"], self.draft["title"])
        self.assertEqual(current["article"]["state"], "待审核")
        self.assertEqual(current["article"]["fact_check"], "待核验")
        self.assertEqual(current["versions"][0]["source_rev"], 1)
        self.assertEqual(current["versions"][0]["images"], 2)
        self.assertEqual(current["versions"][0]["purpose"], "恢复图文")
        with d.engine.connect() as c:
            self.assertEqual(d.one(c, d.distribution)["status"], "已被新版替代")
            self.assertFalse(d.one(c, d.published))
        self.assertEqual(self.read("article/1/versions/1")["choices"], [])
        self.assertEqual([v["rev"] for v in self.read("article/1/versions?before=3")], [2, 1])
        self.post("article/1/restore", dict(rev=4, target=1, mode="文字"), 400)
        self.post("article/1/restore", dict(rev=4, target=3, mode="文字"))
        self.assertEqual(self.png(), original)
        self.assertEqual(self.read()["article"]["title"], "不同的标题")
        self.post("article/1/restore", dict(rev=5, target=2, mode="配图"))
        self.assertEqual(self.png(), preview.content)
        self.assertEqual(self.read()["article"]["title"], "不同的标题")

    def test_stale_uploading_published_or_invalid(self):
        self.post("image/1", self.pic | dict(heading="   "), 400)
        self.post("image/1", self.pic | dict(template="知识"), 400)
        self.post("image/1", self.pic | dict(accent="url()"), 422)
        self.post("image/1", self.pic | dict(_background="../../hidden"), 422)
        self.post("image/2", self.pic | dict(template="流程", content="解析| |还原"), 400)
        self.post("article/1/watermark", dict(rev=1, watermark="a\nb"), 422)
        self.post("image/1", self.pic | dict(heading="第一次更新"))
        self.post("image/1", self.pic, 409)
        self.post("image/1/preview", self.pic, 409)
        self.post("article/1", self.draft, 409)
        self.post("article/1/watermark", dict(rev=1, watermark=""), 409)
        self.post("article/1/restore", dict(rev=1, target=1, mode="配图"), 409)
        self.assertEqual(self.api.get("/api/image/1.png?rev=1").status_code, 409)
        self.assertEqual(self.api.get("/api/article/1/versions/1/image/3.png").status_code, 400)
        with patch("models.call") as generate:
            self.post("background/1?rev=1", {}, 409)
            generate.assert_not_called()
        with d.engine.begin() as c:
            d.add(c, d.distribution, article=1, channel="微信", rev=2, status="上传中")
        self.post("image/1", self.pic | dict(rev=2), 409)
        with d.engine.begin() as c:
            d.edit(c, d.distribution, 1, status="结果待核实")
            d.edit(c, d.articles, 1, state="已发布")
        self.post("image/1", self.pic | dict(rev=2), 409)
        self.post("article/1/restore", dict(rev=2, target=1, mode="配图"), 409)
        self.assertFalse(self.read("article/1/versions/1")["choices"])
        self.assertEqual(self.read()["article"]["rev"], 2)

    def test_two_editors_one_wins(self):
        def save(title):
            return self.api.post("/api/image/1", json=self.pic | dict(heading=title)).status_code

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(save, ["编辑一", "编辑二"]))
        self.assertEqual(sorted(results), [200, 409])
        self.assertEqual(self.read()["article"]["rev"], 2)
        self.assertEqual(len(self.read()["versions"]), 2)
        self.assertIn(self.read("image/1")["asset"]["heading"], ["编辑一", "编辑二"])

    def test_order_is_persistent_and_reversible(self):
        aid = editorial.write(1, "小红书")
        visuals.generate(aid)

        def ids():
            return [v["id"] for v in self.read("article/2")["assets"]]

        initial = ids()
        self.post("order/1", dict(rev=1, ids=[2, 1]), 400)
        self.post("order/2", dict(rev=1, ids=[1, *initial[1:]]), 400)
        self.post("order/2", dict(rev=1, ids=[initial[1], *initial[1:]]), 400)
        self.assertEqual(self.post("order/2", dict(rev=1, ids=initial))["rev"], 1)
        self.post("order/2", dict(rev=1, ids=initial[::-1]))
        self.assertEqual(ids(), initial[::-1])
        self.assertIn("顺序", self.read("article/2/versions/1")["assets"][0]["changes"])
        self.post("order/2", dict(rev=1, ids=initial), 409)
        self.post("article/2/restore", dict(rev=2, target=1, mode="配图"))
        self.assertEqual(ids(), initial)

    def test_watermark_imprint_and_missing_history(self):
        orig = self.png()
        with d.engine.begin() as c:
            d.put(c, d.settings, dict(name="config"), value=d.config(c) | dict(watermark="其他稿件"))
        self.assertEqual(orig, self.png())
        self.post("article/1/watermark", dict(rev=1, watermark=""))
        stamped = self.png()
        self.assertNotEqual(orig, stamped)
        self.post("article/1", self.draft | dict(rev=2, title="保留水印"))
        self.assertEqual(stamped, self.png())
        self.assertEqual("", self.read()["watermark"])
        diff = self.read("article/1/versions/1")
        self.assertTrue(diff["mark_changed"])
        self.post("article/1/restore", dict(rev=3, target=1, mode="配图"))
        self.assertEqual(orig, self.png())
        with d.engine.begin() as c:
            # Simulate a pre-007 archive for which only text was saved.
            c.execute(d.editions.delete().where(d.editions.c.rev == 1))
        self.assertEqual(self.read("article/1/versions/1")["choices"], ["文字"])
        self.assertIsNone(self.read()["versions"][-1]["images"])
        self.assertEqual(self.api.get("/api/article/1/versions/1/image/1.png").status_code, 400)

    def test_illustration_roundtrip_and_storage(self):
        sample = io.BytesIO()
        Image.new("RGB", (32, 32), "#abdddd").save(sample, "PNG")
        original = self.png()
        with patch("models.call", return_value=sample.getvalue()) as generate:
            self.post("background/1?rev=1", {})
            generate.assert_called_once()
        artwork = self.png()
        self.assertNotEqual(original, artwork)
        self.assertEqual(original, self.png("article/1/versions/1/image/1.png"))
        name = next(d.DATA.glob("*.png"))
        self.assertTrue(self.read("image/1")["asset"]["illustrated"])
        self.assertNotIn(name.name, str(self.read()))
        self.post("image/1", self.pic | dict(rev=2, remove_artwork=True))
        self.assertEqual(original, self.png())
        self.assertNotIn(name.name, str(self.read("article/1/versions/2")))
        self.assertEqual(artwork, self.png("article/1/versions/2/image/1.png"))
        self.assertFalse(self.read("image/1")["asset"]["illustrated"])
        with ZipFile(backup.snapshot()) as z:
            self.assertEqual(z.read(name.name), name.read_bytes())
        self.post("article/1/restore", dict(rev=3, target=2, mode="配图"))
        self.assertEqual(artwork, self.png())
        self.post("article/1/restore", dict(rev=4, target=1, mode="配图"))
        name.rename(name.with_suffix(".missing"))
        self.post("article/1/restore", dict(rev=5, target=2, mode="配图"), 400)
        self.assertEqual(original, self.png())
        self.assertEqual(5, self.read()["article"]["rev"])
        for invalid in ("../../something.png", "other.txt"):
            with self.assertRaises(ValueError):
                history.background_file(invalid)

    def test_edit_during_illustration_discards_stale_response(self):
        def race(*args, **kwargs):
            sample = io.BytesIO()
            Image.new("RGB", (32, 32), "#ffeeee").save(sample, "PNG")
            with d.engine.begin() as c:
                editorial.save(c, 1, title="新版本已保存")
            return sample.getvalue()

        with patch("models.call", side_effect=race):
            self.post("background/1?rev=1", {}, 409)
        self.assertEqual(2, self.read()["article"]["rev"])
        self.assertFalse(self.read("image/1")["asset"]["illustrated"])
        self.assertFalse(list(d.DATA.glob("*.png")))
