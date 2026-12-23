"""Human search phrases and synthetic vectors. This file makes no model or collection requests."""

import os
import secrets
from datetime import datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from testing import Isolated, sample_draft

import archive
import db as d
import editorial
import jobs
import models
import providers
import retrieval_terms
import semantics
import writing
from main import app


def populate(count):
    with d.engine.begin() as c:
        for number in range(count):
            event = d.add(c, d.events, title="隔离演示", signature=f"note/{number}")
            topic = d.add(c, d.topics, event=event, angle="测试角度")
            concept = "混合专家模型" if number == 0 else "语音识别"
            d.add(c, d.cards, topic=topic, concept=concept, explanation="测试材料，仅用于回归")
            title = "总参数和激活参数" if number == 0 else f"演示稿 {number}"
            created = (datetime.now(d.TZ) - timedelta(days=30)) if number == 0 else datetime.now(d.TZ)
            d.add(
                c,
                d.articles,
                topic=topic,
                rev=1,
                title=title,
                titles=[],
                intro="摘要 " + str(number),
                platform="微信" if number % 2 == 0 else "小红书",
                body='文章含有 "符号"。' if number == 0 else "语音示例",
                state="已发布" if number % 2 else "待审核",
                tags="#技术课",
                comment="内部备注",
                created=created.isoformat(),
                updated=created.isoformat(),
            )


class History(Isolated):
    def test_full_library_filters_and_aliases(self):
        populate(321)
        c = TestClient(app, headers={"X-Pulse": "1"})

        def find(q="", **fields):
            response = c.get("/api/library", params={"q": q, **fields})
            self.assertEqual(200, response.status_code)
            return response.json()

        result = find()
        self.assertEqual(result["total"], 321)
        self.assertEqual(result["pages"], 17)
        self.assertEqual(len(result["matches"]), archive.PAGE_SIZE)
        self.assertEqual(find(page=90)["matches"][-1]["id"], 1)
        first = find("之前有没有讲过MoE？")
        self.assertEqual(first["total"], 1)
        self.assertEqual(first["matches"][0]["match"], "知识点 · 混合专家")
        self.assertEqual(find("过去30天的混合专家")["total"], 0)
        self.assertEqual(find("哪些内容写过但还没有发布？")["total"], 161)
        self.assertEqual(find(state="未发布", platform="小红书")["total"], 0)
        self.assertEqual(find('含有 "符号"')["total"], 1)
        self.assertEqual(find("ASR", platform="微信", days=1)["total"], 160)
        self.assertEqual(find("#技术课")["total"], 321)
        self.assertEqual(find("内部备注")["total"], 0)
        for value in ('" NEAR/4 (含有', "%_", "%", "*", '" OR "x"'):
            self.assertEqual(find(value)["total"], 0)
        for fields in (
            dict(q="a" * 201),
            dict(q="\n"),
            dict(days=-1),
            dict(state="不明"),
            dict(platform="其他"),
        ):
            self.assertEqual(c.get("/api/library", params=fields).status_code, 400)


class Indexing(Isolated):
    def setUp(self):
        super().setUp()
        self.api = TestClient(app, headers={"X-Pulse": "1"})
        self.env = self.enterContext(
            patch.dict(
                os.environ,
                PULSE_ENABLE_LOCAL="1",
                EMBED_PROVIDER="local",
                EMBED_MODEL="demo",
                EMBED_MODELS="alt",
                EMBED_BASE_URL="http://127.0.0.1:14567/v1",
            )
        )
        self.set_budget(60000)

    def set_budget(self, tokens):
        with d.engine.begin() as c:
            d.put(c, d.settings, dict(name="config"), value=d.config(c) | dict(tokens=tokens, budget=1))

    def status(self):
        return self.api.get("/api/semantic/status").json()

    def enqueue(self, **data):
        result = self.api.post("/api/semantic/index", json={"ticket": self.status()["ticket"]} | data)
        self.assertEqual(200, result.status_code, result.content[:120])
        return result.json()["id"]

    def query(self, q="之前有没有讲过MoE？", **data):
        return self.api.post("/api/semantic", json={"q": q} | data)

    @staticmethod
    def embed(ep, path, body):
        assert ep.role == "EMBED" and path == "embeddings" and "内部备注" not in body["input"]
        x = [1, 0, 0] if "混合专家" in body["input"] or "MoE" in body["input"] else [0, 1, 0]
        return {"data": [{"embedding": x}], "usage": {"total_tokens": 45}}

    def test_no_side_effects_then_search_more_than_fifty(self):
        populate(51)
        with patch("models._send", side_effect=self.embed) as mock:
            result = self.query().json()
            self.assertFalse(result["semantic"])
            self.assertEqual(result["matches"][0]["id"], 1)
            mock.assert_not_called()
            self.assertEqual(self.status()["batch"], semantics.MAX_BATCH)
            self.assertEqual(self.api.post("/api/run", json={"kind": "语义索引"}).status_code, 400)
            while self.status()["missing"]:
                before = mock.call_count
                batch = self.status()["batch"]
                self.assertEqual(self.enqueue(), self.enqueue())
                jobs.work()
                self.assertEqual(self.status()["job"]["status"], "完成")
                self.assertEqual(mock.call_count - before, batch)
            self.assertEqual(mock.call_count, 51)
            top = self.query().json()
            self.assertTrue(top["semantic"])
            self.assertEqual(top["compared"], 51)
            self.assertEqual(top["matches"][0]["id"], 1)
            self.assertEqual(top["matches"][0]["similarity"], 1)
            self.assertEqual(self.query(state="已发布").json()["compared"], 25)
            self.assertEqual(mock.call_count, 53)
            d.init()
            self.assertEqual(self.status()["indexed"], 51)
            with d.engine.begin() as c:
                providers.choose(c, "EMBED", "primary", "alt")
            self.assertEqual(self.status()["indexed"], 0)
            self.assertFalse(self.query().json()["semantic"])
            self.assertEqual(mock.call_count, 53)

    def test_budget_partial_index_cancel_and_resume(self):
        populate(3)
        with patch("models._send", side_effect=self.embed) as send:
            self.set_budget(1)
            self.enqueue()
            jobs.work()
            self.assertEqual(self.status()["job"]["status"], "失败")
            self.assertEqual(self.status()["indexed"], 0)
            send.assert_not_called()
            self.set_budget(10000)
            jid = self.enqueue()
            self.api.post(f"/api/cancel/{jid}", json={})
            jobs.work()
            self.assertEqual(self.status()["job"]["status"], "已取消")
            send.assert_not_called()
            jid = self.enqueue()
            with d.engine.connect() as c:
                params = d.one(c, d.runs, id=jid)["params"]
            semantics.build(params | dict(batch=params["batch"][:1]), jid, lambda: None)
            self.assertEqual(self.status()["indexed"], 1)
            retry = self.api.post("/api/semantic/index", json={"ticket": self.status()["ticket"]})
            self.assertEqual(retry.status_code, 409)
            jobs.work()
            self.assertEqual(send.call_count, 3)
            self.assertEqual(self.status()["indexed"], 3)
            self.assertIn("复用 1 篇", self.status()["job"]["log"][-1])

    def test_edits_reuse_known_text_only(self):
        sample_draft(self)
        state = self.status()
        self.enqueue()
        with d.engine.begin() as c:
            editorial.save(c, 1, title="新的文章", body="正文中的隐私信息")
        with patch("models._send", side_effect=self.embed) as send:
            jobs.work()
            send.assert_not_called()
            self.assertIn("有变", self.status()["job"]["log"][-1])
            self.assertEqual(
                self.api.post("/api/semantic/index", json=dict(ticket=state["ticket"])).status_code, 409
            )
            self.enqueue()
            jobs.work()
            self.assertNotIn("正文中的隐私信息", str(send.call_args))
            self.assertEqual(1, self.status()["indexed"])
            self.api.post("/api/article/1/watermark", json=dict(rev=2, watermark="新水印"))
            self.assertEqual(1, self.status()["indexed"])
            with d.engine.begin() as c:
                editorial.save(c, 1, intro="修改摘要")
            self.assertEqual(self.status()["indexed"], 0)
            send.assert_called_once()

    def test_external_needs_explicit_target_and_unique_operation(self):
        populate(2)
        secret = secrets.token_hex(11)
        self.env.update(
            PULSE_ENABLE_PAID="1",
            EMBED_PROVIDER="openai",
            EMBED_MODEL="test-emb",
            EMBED_BASE_URL="",
            EMBED_API_KEY=secret,
            EMBED_USD_PER_MILLION="2",
        )
        with patch("models._send", side_effect=self.embed) as send:
            state = self.status()
            self.assertFalse(state["local"])
            self.assertGreater(state["estimate"], 0)
            self.assertNotIn(secret, str(state))
            self.assertEqual(
                self.api.post("/api/semantic/index", json=dict(ticket=state["ticket"])).status_code, 400
            )
            self.enqueue(allow_remote=True)
            self.env["EMBED_USD_PER_MILLION"] = "5"
            jobs.work()
            self.assertEqual(self.status()["job"]["status"], "失败")
            send.assert_not_called()
            self.enqueue(allow_remote=True)
            jobs.work()
            self.assertEqual(send.call_count, 2)
            self.assertEqual(self.query().status_code, 400)
            params = dict(
                target=self.status()["target"], allow_remote=True, request_id="test-embedding-query"
            )
            self.assertTrue(self.query(**params).json()["semantic"])
            self.assertFalse(self.query(**params).json()["semantic"])
            self.assertEqual(send.call_count, 3)
            self.env["EMBED_MODEL"] = "new-demo"
            self.assertEqual(self.query(**params).status_code, 409)
            self.assertEqual(send.call_count, 3)

    def test_rerank_is_visible_and_optional(self):
        populate(2)
        self.assertLessEqual(set(retrieval_terms.VOCABULARY), set(writing.library()))
        self.assertNotIn("混合专家模型", retrieval_terms.cues("AMOEBAS"))
        with patch("models._send", return_value=dict(data=[dict(embedding=[1, 0, 1])])):
            preview = self.status()["preview"]
            self.assertEqual(len(preview), 2)
            self.assertNotIn("内部备注", str(preview))
            self.enqueue()
            jobs.work()
            first = self.query("专家路由怎样工作").json()["matches"][0]
            self.assertEqual(first["id"], 1)
            self.assertEqual(first["cue"], "专家路由")
            self.assertAlmostEqual(first["similarity"], 1)
            self.assertEqual(first["bonus"], 0.11)
            other = self.query("专家路由怎样工作", enrich=False).json()["matches"][0]
            self.assertEqual(other["id"], 2)
            self.assertEqual(other["bonus"], 0)

    def test_bad_vector_or_failed_response(self):
        populate(1)
        with patch("models._send", side_effect=self.embed):
            self.enqueue()
            jobs.work()
        for bad in ("123", [1, 0, "0"], [True, 0, 0], [0.0, 1e-260, 0], [10**352, 0, 0], {"1": 123}):
            self.assertFalse(models.valid_vector(bad))
        for reply in ([2, 3], [0, 0, 0], [float("inf")], [1] * 16400):
            with patch("models._send", return_value=dict(data=[dict(embedding=reply)])):
                result = self.query().json()
                self.assertFalse(result["semantic"])
                self.assertIn("全文搜索", result["message"])
        self.assertEqual(self.status()["indexed"], 1)
        self.assertIsNone(models.options("REVIEW"))
