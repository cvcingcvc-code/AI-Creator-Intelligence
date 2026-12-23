"""Synthetic paragraph and export tests. All proposed edits require explicit application."""

import io
import os
import zipfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from testing import Isolated, sample_draft

import db as d
from main import app
from writing import revisions


class Revisions(Isolated):
    def setUp(self):
        super().setUp()
        self.aid = sample_draft(self)
        self.api = TestClient(app, headers={"X-Pulse": "1"})
        self.current = self.get()
        self.before = "在这个过程中，我们需要对两份退货规则进行对比。请先检查订单日期，再进行判断。"

    def get(self):
        return self.api.get("/api/article/1").json()

    def propose(self, **options):
        data = {"article": 1, "rev": 1, "body": self.before} | options
        return self.api.post("/api/rewrite", json=data)

    def local_model(self):
        self.enterContext(
            patch.dict(
                os.environ,
                PULSE_ENABLE_LOCAL="1",
                TEXT_PROVIDER="local",
                TEXT_MODEL="test",
                TEXT_BASE_URL="http://127.0.0.1:11223/v1",
            )
        )
        with d.engine.begin() as c:
            d.put(c, d.settings, dict(name="config"), value=d.config(c) | dict(tokens=10000))

    def test_modes_local_protected_and_no_write(self):
        self.local_model()
        fact = self.current["generation"]["context"]["fact"]
        with patch("models._send") as send:
            for mode, body, term in [
                ("口语化", self.before, "这时"),
                ("拆分长句", self.before, "\n\n"),
                ("补充练习", self.before, "假设场景"),
                ("解释术语", "MCP 是什么？", "权限"),
                ("解释术语", "如何用向量索引找文件？", "近似"),
                ("去掉夸张", "这项技术一定能完美解决问题。", "有可能"),
                ("提出问题", self.before, "？"),
            ]:
                with self.subTest(mode=mode):
                    r = self.propose(mode=mode, body=body).json()
                    self.assertIn(term, r["body"])
                    self.assertNotEqual(body, r["body"])
                    self.assertEqual("".join(p["text"] for p in r["changes"] if p["kind"] != "insert"), body)
                    self.assertEqual(
                        "".join(p["text"] for p in r["changes"] if p["kind"] != "delete"), r["body"]
                    )
            for piece in (fact, fact[:20], fact[10:] + "阅读这段介绍。"):
                result = self.propose(body=piece, use_model=True, request_id="locked-selection").json()
                self.assertTrue(result["locked"])
                self.assertEqual(result["body"], piece)
            send.assert_not_called()
        self.assertEqual(self.get()["article"], self.current["article"])
        self.assertEqual(self.propose(rev=9).status_code, 400)
        self.assertEqual(self.propose(body="   ").status_code, 422)
        self.assertEqual(self.propose(use_model=True).status_code, 422)

    def test_guard_and_unique_request(self):
        self.local_model()
        revised = "先看清订单日期，再比较两份退货规则。你觉得应该参照哪一份？"
        with patch("models._send", return_value={"choices": [{"message": {"content": revised}}]}) as post:
            first = self.propose(use_model=True, request_id="sample-request-01").json()
            again = self.propose(use_model=True, request_id="sample-request-01").json()
            self.assertEqual(first["body"], revised, first)
            self.assertIn("重复计费", again["message"])
            self.assertNotIn(self.current["generation"]["context"]["fact"], str(post.call_args))
            post.assert_called_once()
        with patch(
            "models._send",
            return_value={"choices": [{"message": {"content": revised + "我实测有 80% 的提升。"}}]},
        ):
            r = self.propose(use_model=True, request_id="sample-request-02").json()
            self.assertEqual(r["method"], "本地建议")
            self.assertIn("模型建议未采用", r["message"])
            self.assertNotIn("80%", str(r))
        self.assertEqual(self.get()["article"], self.current["article"])
        self.assertTrue(revisions.check("不能忽略问题的限制条件", "要忽略问题的限制条件", "口语化"))
        self.assertTrue(
            revisions.check("例如退货期限是 7 天，请仔细核对。", "例如退货期限，请仔细核对。", "口语化")
        )

    def test_preserve_quotations(self):
        source = "顾客说“需要注意的是”这几个字时，请进行检查。"
        out, _ = revisions.local(source, "口语化", {})
        self.assertIn("“需要注意的是”", out)
        self.assertNotIn("进行检查", out)
        unchanged, _ = revisions.local("这句话没有匹配的术语。", "解释术语", {})
        self.assertEqual(unchanged, "这句话没有匹配的术语。")

    def test_live_preview_and_export(self):
        original = self.current["article"]
        draft = {k: original[k] for k in ("title", "body", "tags", "comment", "intro", "rev")}
        draft.update(title="我正在修改", intro="新版摘要")
        draft["body"] += "\n\n<script>alert(1)</script>\n\n测试预览"
        preview = self.api.post("/api/article/1/preview", json=draft).json()
        self.assertFalse(preview["saved"])
        self.assertIn("测试预览", preview["html"])
        self.assertNotIn("<script>", preview["html"])
        self.assertEqual(preview["html"].count("<img "), 1)
        self.assertLess(preview["html"].index("→"), preview["html"].index("<img "))
        self.assertLess(preview["html"].index("<img "), preview["html"].index("#AI知识"))
        self.assertEqual(self.get()["article"], original)
        self.assertEqual(self.api.post("/api/article/1", json=draft).status_code, 200)
        self.assertEqual(self.get()["article"]["intro"], "新版摘要")
        self.assertEqual(self.api.post("/api/article/1/preview", json=draft).status_code, 409)
        self.assertEqual(self.api.get("/api/export/1/html?rev=1").status_code, 409)
        out = self.api.get("/api/export/1/zip?rev=2")
        with zipfile.ZipFile(io.BytesIO(out.content)) as z:
            self.assertEqual(z.read("摘要.txt").decode(), "新版摘要")
            self.assertIn("我正在修改", z.read("正文.md").decode())
            self.assertIn("data:image/png;base64,", z.read("article.html").decode())
        self.assertEqual(
            self.api.post("/api/article/1", json=draft | dict(title="    ", rev=2)).status_code, 422
        )

    def test_previous_edit_clients_keep_the_summary(self):
        a = self.current["article"]
        draft = {k: a[k] for k in ("title", "body", "tags", "comment", "rev")}
        r = self.api.post("/api/article/1", json=draft)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.get()["article"]["intro"], a["intro"])
