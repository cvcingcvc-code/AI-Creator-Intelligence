"""Isolated deterministic regression. No public writes or paid calls."""

import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    PULSE_DATA=tmp.name,
    PULSE_DATABASE_URL="",
    PULSE_PASSWORD="",
    WECHAT_APPID="",
    WECHAT_SECRET="",
    PULSE_ENABLE_PAID="",
)
from fastapi.testclient import TestClient

import collector
import db as d
import editorial as ed
import jobs
import visuals
from main import app


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d.init()
        with d.engine.begin() as c:
            c.execute(d.sources.update().values(enabled=False))
            c.execute(d.sources.update().where(d.sources.c.name == "Claude Code").values(enabled=True))
        cls.client = TestClient(app, headers={"X-Pulse": "1"})
        sample = (
            "Claude Code 发布 test",
            "https://github.com/anthropics/claude-code/releases/tag/test",
            d.now(),
            "Tool use and code example " * 8,
            None,
        )
        with patch("collector.fetch", return_value=([sample], None)):
            collector.collect()
            collector.collect()
        ed.analyze()
        with patch("editorial.get_bytes", return_value=b"<title>test</title>"):
            ed.research(1)
        for platform in ["微信", "小红书"]:
            aid = ed.write(1, platform)
            visuals.generate(aid)
            ed.review(aid)

    def post(self, path, data):
        return self.client.post("/api/" + path, json=data)

    def test_backup(self):
        import sqlite3

        import backup

        arc = backup.snapshot()
        dest = Path(tmp.name) / "restore"
        backup.restore(arc, dest)
        with sqlite3.connect(dest / "pulse.db") as c:
            self.assertEqual(c.execute("select count(*) from articles").fetchone()[0], 2)
        with self.assertRaises(ValueError):
            backup.restore(arc, dest)

    def test_layouts(self):
        from io import BytesIO
        from xml.etree.ElementTree import fromstring

        from PIL import Image

        with d.engine.connect() as c:
            base = d.one(c, d.assets, id=2)
        for template in ["对比", "时间线", "架构", "流程"]:
            params = base | {
                "template": template,
                "content": "版本一|版本二" if template == "对比" else "A|B|C",
            }
            for platform in ["微信", "小红书"]:
                vector = visuals.render(params, platform, "小北的AI实验室", "svg")
                self.assertIn("小北的AI实验室", vector.decode())
                self.assertEqual(fromstring(vector).attrib["width"], "1080")
                img = Image.open(BytesIO(visuals.render(params, platform, "小北的AI实验室")))
                self.assertEqual(img.height, 920 if platform == "微信" else 1440)

    def test_evidence(self):
        state = self.client.get("/api/state").json()
        self.assertEqual(len(state["raw_items"]), 1)
        data = self.client.get("/api/topic/1").json()
        self.assertEqual(data["score"]["parts"][2]["score"], 0)
        self.assertEqual(data["score"]["parts"][2]["reason"], "数据不足")
        self.assertEqual(sum(p["max"] for p in data["score"]["parts"]), 100)
        self.assertEqual(len(state["visual_assets"]), 9)
        self.assertTrue(self.client.get("/api/search?q=上下文").json())

    def test_model_budget_and_failure(self):
        import models

        with (
            patch.dict(
                os.environ,
                PULSE_ENABLE_PAID="1",
                TEXT_BASE_URL="https://example.org/v1",
                TEXT_MODEL="mock",
                TEXT_API_KEY=secrets.token_hex(12),
                TEXT_USD_PER_MILLION="1",
            ),
            patch("models.httpx.post") as model,
        ):
            self.assertIsNone(models.call("TEXT", "test", 12))
            model.assert_not_called()
            with d.engine.begin() as c:
                d.put(c, d.settings, dict(name="config"), value={"tokens": 1200, "budget": 0.5})
            model.side_effect = TimeoutError()
            self.assertIsNone(models.call("TEXT", "one", 250))
            self.assertIsNone(models.call("TEXT", "two", 1000))
            self.assertEqual(model.call_count, 1)
            with d.engine.connect() as c:
                self.assertIn("降级", d.rows(c, d.usage)[0]["status"])

    def test_search_and_style(self):
        self.assertEqual(self.post("style", {"name": "标题", "content": "如何认识 AI？"}).status_code, 200)
        self.assertEqual(self.client.get("/api/state").json()["profiles"][0]["prefs"]["问句数"], 1)
        result = self.post("semantic", {"q": "之前有没有讲过上下文？"}).json()
        self.assertFalse(result["semantic"])
        self.assertTrue(result["matches"])

    def test_queue(self):
        j = jobs.enqueue("整理")
        self.assertEqual(j, jobs.enqueue("整理"))
        self.post("cancel/" + str(j), {})
        jobs.work()
        with d.engine.connect() as c:
            self.assertEqual(d.one(c, d.runs, id=j)["status"], "已取消")
        j = jobs.enqueue("全网检索")
        with patch("collector.collect", side_effect=RuntimeError("offline")):
            for _ in range(3):
                jobs.work()
        with d.engine.connect() as c:
            failed = d.one(c, d.runs, id=j)
            self.assertEqual((failed["status"], failed["attempts"]), ("失败", 3))

    def test_scheduler_and_recovery(self):
        from datetime import datetime

        clock = datetime(2026, 5, 1, 8, 30, tzinfo=d.TZ)
        jobs.tick(clock)
        jobs.tick(clock)
        with d.engine.begin() as c:
            slots = d.rows(c, d.runs, d.runs.c.slot.is_not(None))
            self.assertEqual(len(slots), 1)
            d.edit(c, d.runs, slots[0]["id"], status="执行中")
            d.put(c, d.settings, dict(name="config"), value={"paused": True})
        jobs.start()
        try:
            for _ in range(30):
                time.sleep(0.1)
                with d.engine.connect() as c:
                    if d.one(c, d.runs, id=slots[0]["id"])["status"] == "完成":
                        return
            self.fail("recovered job not executed")
        finally:
            jobs.shutdown()

    def test_manual_and_no_publish(self):
        def decide(action, text=""):
            return self.post("decision/2", dict(action=action, rev=1, text=text))

        self.assertEqual(decide("准备").status_code, 400)
        self.assertEqual(decide("通过").status_code, 400)
        for action in ["核验", "通过", "准备"]:
            self.assertEqual(decide(action).status_code, 200)
        self.assertEqual(decide("准备").status_code, 400)
        self.assertEqual(decide("已发布", "https://example.org/1").status_code, 400)
        self.assertFalse(self.client.get("/api/state").json()["publish_records"])
        self.assertEqual(decide("已发布", "https://www.xiaohongshu.com/explore/test").status_code, 200)
        self.assertEqual(decide("已发布", "https://www.xiaohongshu.com/explore/test").status_code, 400)
        self.assertEqual(self.post("performance/2", {"阅读": 25, "收藏": 2}).status_code, 200)
        self.assertEqual(self.client.get("/api/state").json()["report"]["records"][0]["收藏率"], 8)

    def test_wechat_mock(self):
        for action in ["核验", "通过"]:
            self.assertEqual(self.post("decision/1", dict(action=action, rev=1)).status_code, 200)
        data = {"rev": 1, "confirm": "仅保存微信草稿"}
        self.assertEqual(self.post("wechat/draft/1", data).status_code, 400)
        replies = [
            {"access_token": "mock", "expires_in": 7200},
            {"total_count": 0},
            {"media_id": "cover"},
            {"url": "https://example.org/mock.png"},
            {"media_id": "draft"},
        ]
        with (
            patch.dict(os.environ, WECHAT_APPID="mock", WECHAT_SECRET=secrets.token_hex(12)),
            patch(
                "wechat.httpx.request",
                side_effect=[Mock(status_code=200, json=Mock(return_value=r)) for r in replies],
            ) as mock,
        ):
            self.assertEqual(self.post("wechat/check", {}).status_code, 200)
            r = self.post("wechat/draft/1", data)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(self.post("wechat/draft/1", data).status_code, 400)
            self.assertEqual(
                [r.args[1].split("cgi-bin/")[1] for r in mock.call_args_list],
                ["stable_token", "draft/count", "material/add_material", "media/uploadimg", "draft/add"],
            )
            self.assertNotIn(
                "mock", self.client.get("/api/state").json()["distribution_jobs"][0].get("status", "")
            )
        with d.engine.connect() as c:
            self.assertFalse(d.one(c, d.published, article=1))

    def test_guards(self):
        self.assertEqual(
            self.client.post(
                "/api/run", json={"kind": "整理"}, headers={"origin": "https://invalid.example"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.post("entry", dict(kind="订阅源", word="local", value="https://127.0.0.1/test")).status_code,
            400,
        )
        self.assertEqual(
            self.post("article/1", dict(title="bad", body="wrong", tags="", comment="", rev=999)).status_code,
            409,
        )
        admin, viewer = secrets.token_hex(12), secrets.token_hex(12)
        with patch.dict(os.environ, PULSE_PASSWORD=admin, PULSE_VIEWER_PASSWORD=viewer):
            self.assertEqual(self.client.get("/api/state", auth=("viewer", viewer)).status_code, 200)
            self.assertEqual(
                self.client.post("/api/run", json={"kind": "整理"}, auth=("viewer", viewer)).status_code, 403
            )
            self.assertEqual(self.client.get("/api/state").status_code, 401)
            self.assertEqual(self.client.get("/api/state", auth=("admin", admin)).status_code, 200)


if __name__ == "__main__":
    unittest.main()
