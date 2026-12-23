"""Only the supplied project release and marked synthetic observations below are used in these tests."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from testing import Isolated

import angles
import collector
import db as d
import editorial as ed
import jobs
from draft_history import Conflict
from main import app

TEXT = "MCP tools for the sample app and its context window use different controls."


class Angles(Isolated):
    def setUp(self):
        super().setUp()
        self.client = TestClient(app, headers={"X-Pulse": "1"})
        self.use("Claude Code")
        self.enterContext(patch("editorial.get_bytes", return_value=b"<title>test</title>"))
        self.collect(1, TEXT)
        self.assertEqual(len(self.detail()["angles"]["options"]), 2)

    def collect(self, n, summary):
        row = (
            f"Claude Code release v1.0.{n}",
            f"https://github.com/anthropics/claude-code/releases/tag/v1.0.{n}",
            d.now(),
            summary,
            None,
        )
        with patch("collector.fetch", return_value=([row], None)):
            collector.collect()
        ed.analyze()

    def detail(self, n=1):
        response = self.client.get(f"/api/topic/{n}")
        self.assertEqual(response.status_code, 200, response.text[:190])
        return response.json()

    def change(self, key="context", n=1, version=None):
        if not version:
            version = self.detail(n)["angles"]["revision"]
        return self.client.post(f"/api/topic/{n}/angle", json={"key": key, "revision": version})

    def summary(self, string):
        with d.engine.begin() as c:
            d.edit(c, d.observations, 1, summary=string)

    def radar(self, angle):
        return self.client.get("/api/radar", params={"angle": angle}).json()

    def test_score_refresh_auto_and_research(self):
        ed.research(1)
        old = self.detail()
        self.assertFalse(old["note_stale"])
        self.assertEqual(self.radar("多个角度")["total"], 1)
        self.assertEqual(old["card"]["concept"], "MCP 工具发现")
        self.assertEqual(self.change().status_code, 200)
        new = self.detail()
        self.assertEqual(self.radar("已手选")["total"], 1)
        self.assertEqual(new["card"]["concept"], "上下文窗口")
        self.assertGreater(new["score"]["id"], old["score"]["id"])
        self.assertIn("上下文窗口", str(new["score"]["parts"]))
        self.assertEqual(new["note"]["findings"]["编辑建议"], new["card"]["sample"])
        self.assertEqual(old["note"]["evidence"], new["note"]["evidence"])
        self.assertIn("context window", new["angles"]["options"][1]["quote"])
        d.init()
        ed.analyze()
        self.assertEqual(self.detail()["card"], new["card"])
        self.assertEqual(self.detail()["score"]["id"], new["score"]["id"])
        self.assertFalse(self.change().json()["changed"])
        self.assertEqual(self.change("").status_code, 200)
        reset = self.detail()
        self.assertFalse(reset["angles"]["pinned"])
        self.assertEqual(len(reset["angles"]["log"]), 2)
        self.assertEqual(reset["card"]["concept"], old["card"]["concept"])

    def test_only_observed_words_concurrency_and_busy_queue(self):
        version = self.detail()["angles"]["revision"]
        self.assertEqual(self.change("tools").status_code, 400)
        self.assertEqual(self.change("../mcp").status_code, 422)
        with ThreadPoolExecutor(max_workers=2) as pool:
            writes = list(pool.map(lambda k: self.change(k, version=version).status_code, ["mcp", "context"]))
        self.assertEqual(sorted(writes), [200, 409])
        self.assertEqual(len(self.detail()["angles"]["log"]), 1)
        jobs.enqueue("分析")
        self.assertEqual(self.change("").status_code, 409)
        self.assertEqual(len(self.detail()["angles"]["log"]), 1)

    def test_revised_source_skips_before_calls_and_survives_old_tab(self):
        self.assertEqual(self.change().status_code, 200)
        ed.research(1)
        version = self.detail()["angles"]["revision"]
        self.summary(TEXT.replace("context window", "capacity"))
        name = "PULSE_NOT_A_REAL_SERVICE"
        with patch("models._send") as outbound, patch("editorial.get_bytes", return_value=name) as network:
            with self.assertRaises(Conflict):
                ed.write(1, "微信")
            ed.analyze()
            self.assertTrue(self.detail()["angles"]["expired"])
            self.assertTrue(self.detail()["note_stale"])
            self.assertFalse(self.detail()["event"]["analysis"]["suitable"])
            self.assertEqual(self.radar("需重选")["total"], 1)
            self.assertEqual(self.change("mcp", version=version).status_code, 409)
            self.assertEqual(self.change("context").status_code, 400)
            with d.engine.connect() as c:
                self.assertFalse(ed.ranked(c))
            outbound.assert_not_called()
            network.assert_not_called()
        self.assertEqual(self.change("mcp").status_code, 200)
        self.assertFalse(self.detail()["angles"]["expired"])
        ed.write(1, "微信")
        self.assertFalse(self.detail()["note_stale"])

    def test_first_article_locks_selection_and_material_for_other_platform(self):
        self.assertEqual(self.change().status_code, 200)
        wx = ed.write(1, "微信")
        self.assertTrue(self.detail()["angles"]["locked"])
        self.assertEqual(self.change("mcp").status_code, 409)
        self.summary("This later observation has MCP but not the selected technical term.")
        ed.analyze()
        ed.research(1)
        xhs = ed.write(1, "小红书")
        with d.engine.connect() as c:
            records = [d.one(c, d.origins, article=aid) for aid in (wx, xhs)]
            self.assertEqual(records[0]["note"], records[1]["note"])
            self.assertEqual(records[1]["context"]["selected_angle"]["anchor"], "context window")
            self.assertEqual(records[1]["context"]["paired_article"], wx)
            self.assertEqual(d.one(c, d.cards, topic=1)["concept"], "上下文窗口")
        self.assertEqual(self.radar("已手选")["total"], 0)

    def test_duplicate_lesson_never_forces_automatic_reuse(self):
        ed.write(1, "微信")
        self.collect(
            2,
            "A different update. Additional support for MCP. A context window indicator lets you check the size in your editor.",
        )
        detail = self.detail(2)
        self.assertEqual(detail["card"]["concept"], "上下文窗口")
        mcp = next(v for v in detail["angles"]["options"] if v["key"] == "mcp")
        self.assertEqual(mcp["history"]["recent"][0]["id"], 1)
        self.assertTrue(self.change("mcp", 2).json()["changed"])
        self.assertIn("相同知识点", self.detail(2)["score"]["parts"][-1]["reason"])
        with d.engine.connect() as c:
            self.assertFalse(ed.ranked(c))
            self.assertEqual(angles.latest(c, 2)[2]["lesson"], "mcp")

    def test_change_and_score_are_atomic(self):
        with patch("main.scoring.score", side_effect=ValueError("模拟中断")):
            self.assertEqual(self.change().status_code, 400)
        self.assertFalse(self.detail()["angles"]["log"])
        self.assertEqual(self.detail()["card"]["concept"], "MCP 工具发现")
