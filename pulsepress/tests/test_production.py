"""Editorial provenance. Everything here uses synthetic evidence and mocked model replies."""

import os
from unittest.mock import patch

from fastapi.testclient import TestClient
from testing import Isolated

import collector
import db as d
import editorial as ed
import models
from main import app
from writing import guard, production


def answer(text):
    return {"choices": [{"message": {"content": text}}], "usage": {"total_tokens": 77}}


class Production(Isolated):
    def setUp(self):
        super().setUp()
        self.client = TestClient(app, headers={"X-Pulse": "1"})
        self.use("Claude Code")
        self.enterContext(
            patch.dict(
                os.environ,
                PULSE_ENABLE_LOCAL="1",
                **{
                    role + "_" + name: value
                    for role in ("TEXT", "REVIEW")
                    for name, value in dict(
                        PROVIDER="local", MODEL="test", BASE_URL="http://127.0.0.1:12345/v1"
                    ).items()
                },
            )
        )
        self.source = "https://github.com/anthropics/claude-code/releases/tag/v1"
        sample = (
            "Claude Code v1 · context window",
            self.source,
            d.now(),
            "Context window. Test data only.",
            None,
        )
        with patch("collector.fetch", return_value=([sample], None)):
            collector.collect()
        ed.analyze()
        with patch("editorial.get_bytes", return_value=b"<title>v1</title>"):
            ed.research(1)
        self.config()
        with d.engine.connect() as c:
            self.args = [1, d.one(c, d.events), d.one(c, d.cards), d.one(c, d.notes), "微信"]
        self.local = ed.compose(*self.args[1:])
        self.proposal = "顾客问周五买的杯子能不能退，把整个店铺文件夹交给助手，它能找到哪条店规？"

    def config(self, **kwargs):
        cfg = dict(tokens=60000, writing_mode="自动", budget=0) | kwargs
        with d.engine.begin() as c:
            d.put(c, d.settings, dict(name="config"), value=d.config(c) | cfg)

    def read(self, aid=1):
        return self.client.get(f"/api/article/{aid}").json()

    def test_accepted_opener_redaction_and_frozen_origin(self):
        marker = "私有偏好文章不会发送"
        self.client.post("/api/style", json=dict(name="例子", content=marker))
        with patch("models._send", return_value=answer(self.proposal)) as post:
            aid = ed.write(1, "微信")
            self.assertEqual(ed.write(1, "微信"), aid)
            post.assert_called_once()
            sent = str(post.call_args)
            self.assertNotIn(marker, sent)
            self.assertNotIn(self.source, sent)
            self.assertNotIn("Context window", sent)
        data = self.read()
        orig = data["generation"]
        self.assertEqual(orig["method"], "模型开头润色")
        self.assertEqual(orig["context"]["style_count"], 1)
        self.assertEqual(orig["checks"]["call"]["tokens"], 77)
        self.assertTrue(data["article"]["body"].startswith(self.proposal))
        self.assertEqual(data["article"]["body"].count(orig["context"]["fact"]), 1)
        self.assertNotIn(marker, str(data))
        self.assertNotIn("note", orig)
        with d.engine.begin() as c:
            d.edit(c, d.notes, 1, evidence=[dict(name="另一份研究", url="https://example.org/new")])
            ed.save(c, aid, title="手动改标题")
        again = self.read()
        self.assertEqual(data["generation"], again["generation"])
        self.assertEqual(data["note"], again["note"])
        self.assertIn(self.source, again["html"])
        self.assertNotIn("example.org/new", again["html"])
        self.assertEqual(again["article"]["fact_check"], "待核验")

    def test_accept_full_article_without_news_rewrite(self):
        self.config(writing_mode="全文改写")

        def send(ep, path, payload):
            text = payload["messages"][1]["content"]
            self.assertEqual(text.count(guard.SOURCE), 1)
            self.assertNotIn("#AI知识", text)
            self.assertNotIn("Claude Code", text)
            revision = (
                self.proposal
                + "假设你是今天值班的客服，交接前要把答复的依据和生效日期都写清楚。先翻活动页，还是先看最新手册呢？"
            )
            return answer(revision + "\n\n" + text.partition("\n\n")[2])

        with patch("models._send", side_effect=send):
            result, record = production.generate(*self.args, self.local)
        self.assertEqual(record["checks"]["issues"], [])
        self.assertTrue(record["checks"]["accepted"])
        self.assertTrue(result["body"].startswith(self.proposal))
        self.assertEqual(result["body"].count(record["context"]["fact"]), 1)
        self.assertEqual(result["body"].count("#AI知识"), 1)

    def test_fallback_for_claim_and_no_duplicate_on_retry(self):
        unsafe = "我实测九天一定能退款！" + self.proposal
        with patch("models._send", return_value=answer(unsafe)) as post:
            first, log = production.generate(*self.args, self.local)
            after, retried = production.generate(*self.args, self.local)
            post.assert_called_once()
        self.assertEqual(first, self.local)
        self.assertEqual(first, after)
        self.assertFalse(log["checks"]["accepted"])
        self.assertNotIn(unsafe, str(log))
        self.assertIn("数字", str(log))
        self.assertIn("经历", str(log))
        self.assertIn("避免重复计费", str(retried))
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.model_requests)), 1)
            self.assertEqual(d.one(c, d.usage)["tokens"], 77)

    def test_timeout_never_repeats_billable_request(self):
        with patch("models._send", side_effect=TimeoutError("sensitive")) as post:
            self.assertIsNone(models.call("TEXT", "x", 97, operation="example"))
            self.assertIsNone(models.call("TEXT", "x", 97, operation="example"))
            post.assert_called_once()
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.model_requests)), 1)
            self.assertNotIn("sensitive", str(d.one(c, d.call_details)))
            self.assertGreater(d.one(c, d.usage)["tokens"], 97)

    def test_disabled_or_exhausted(self):
        for cfg in (dict(writing_mode="本地专题"), dict(tokens=1)):
            self.config(**cfg)
            with patch("models._send") as send:
                fields, record = production.generate(*self.args, self.local)
                send.assert_not_called()
            self.assertEqual(fields, self.local)
            self.assertFalse(record["checks"]["accepted"])
            self.assertTrue(record["checks"]["issues"])

    def test_review_selects_questions_not_conclusions(self):
        self.config(writing_mode="本地专题")
        aid = ed.write(1, "微信")
        reply = "资料 P2\n逻辑：P3\n资料 P5\n平台 P8888\n信息准确无误，已经核验。"
        with patch("models._send", return_value=answer(reply)) as send:
            ed.review(aid)
            ed.review(aid)
            data = self.read()
            self.assertEqual(data["review"]["result"]["selected"], ["资料", "逻辑"])
            self.assertIn(self.local["body"].splitlines()[0], data["article"]["review"][-1][1])
            self.assertNotIn("准确无误", str(data))
            self.assertNotIn("P8888", str(data))
            self.assertEqual(data["article"]["fact_check"], "待核验")
            selected = self.client.post("/api/decision/1", json={"action": "核验", "rev": 1})
            self.assertEqual(selected.status_code, 200)
            send.assert_called_once()
            with d.engine.begin() as c:
                ed.save(c, aid, title="新标题")
            self.assertIsNone(self.read()["review"])
            self.assertEqual(self.read()["article"]["fact_check"], "待核验")
            with self.assertRaises(ValueError):
                ed.review(aid, expected=1)
            send.assert_called_once()
            ed.review(aid)
            self.assertEqual(send.call_count, 2)
        self.assertEqual(
            guard.questions({"P1": "原文"}, "已核验\n逻辑 P1 已经核验\n资料 P1 https://example.org"), {}
        )

    def test_review_cannot_overwrite_concurrent_edit(self):
        self.config(writing_mode="本地专题")
        aid = ed.write(1, "微信")

        def send(*args):
            with d.engine.begin() as c:
                ed.save(c, aid, title="同期保存的修改")
            return answer("逻辑 P2")

        with patch("models._send", side_effect=send), self.assertRaisesRegex(ValueError, "已修改"):
            ed.review(aid)
        data = self.read()
        self.assertIsNone(data["review"])
        self.assertEqual(data["article"]["title"], "同期保存的修改")
        self.assertFalse(data["article"]["review"])

    def test_only_known_sections_or_exact_quotes(self):
        sections = {"P1": "这是一个测试用例里的标题", "P3": "人工核对关键词和日期"}
        questions = guard.questions(sections, "P12 P3 P1")
        self.assertEqual(list(questions), ["P3", "P1"])
        self.assertIn("建议复读", questions["P3"])
        self.assertFalse(guard.questions(sections, "P1: **内容均已核验现在就能发布**"))
        valid = guard.questions(sections, "P3: **人工核对关键词和日期**")
        self.assertIn("P3", valid)
        self.assertFalse(guard.questions(sections, "P4: **人工核对关键词和日期**"))

    def test_guard(self):
        self.assertFalse(guard.additions("100 元，50 %", "100元，50%"))
        self.assertTrue(guard.additions("100 元", "100倍"))
        self.assertTrue(guard.additions("收入 50", "收入 50 万"))
        self.assertTrue(guard.opener("条件，结果？", "条件。结果？"))
        wrong = "顾客问周五买的杯子能不能退，把整个店铺文件夹交给助手，它多久能处理？"
        self.assertIn("改写遗漏了提问对象", guard.opener(self.local["body"].splitlines()[0], wrong))
        for bad in (
            "我亲测没问题",
            "据统计",
            "https://example.org",
            "一定能",
            "不用担心，保证成功",
            "九天",
            "百分之三十倍",
            "2万元",
            "<a>",
        ):
            self.assertTrue(guard.opener(self.local["body"], bad + self.proposal), bad)
        ctx = guard.SOURCE
        for attempt in ("", ctx, ctx + ctx, "含有新的经历，我赚了三百元。"):
            self.assertTrue(guard.article(self.local["body"], attempt, "资料已固定", "微信")[1])


class OpenerChecks(Isolated):
    def test_retains_narrative_and_question(self):
        before = "9.8 元和 10.1 元，假设你手上的账本只能记到整数，四舍五入之后，两笔都会写成 10 元。"
        after = "9.8元和10.1元，如果手上的账本只能记录整数，四舍五入后两笔都会写成10元。"
        payload = production.opener_payload(before, {"fact": "锁定段落"})
        self.assertEqual(payload[0], before)
        self.assertIn("叙述", payload[2])
        self.assertFalse(guard.opener(before, after))
        self.assertTrue(guard.opener(before, after[:-1] + "？"))
        self.assertTrue(guard.opener(before, after.replace("如果", "")))
        self.assertTrue(guard.opener(before, after.replace("两笔", "三笔")))
        self.assertTrue(guard.opener(before, after.replace("9.8元和10.1元", "10.1元和9.8元")))
        self.assertFalse(production.opener_payload("先给你一个例子。", {"fact": "锁定段落"}))
        self.assertFalse(
            production.opener_payload(
                "「这是一段逐字引用的完整原话，整段需要保留，不该被改写。」", {"fact": "锁定段落"}
            )
        )
        q = "给 AI 两份虚构的退货说明。旧版写三天，新版写七天，下月一日起的订单才适用。再问一句「周五下的单，退货期限是几天？」"
        self.assertTrue(guard.question(q))
        q2 = q.replace("再问一句", "然后问它")
        self.assertFalse(guard.opener(q, q2))
        self.assertTrue(guard.opener(q, q2[:-1]))
        self.assertTrue(guard.opener(q, q2.replace("？", "。")))

    def test_drops_incomplete_or_changed_story(self):
        before = "有件事挺容易让人误会。你只按了一次发送，背后可能已经有好几个程序轮流干活了。"
        after = "有件事容易让人误解，你只按了一次发送，背后可能已经有多个程序在同时工作。"
        self.assertTrue(guard.opener(before, after))
        before = "把同一张海报上的两个人写成了“同事”，两个名字一个都没写错。错的是中间那条关系。"
        after = "把同一张海报上的两个人写成了“同事”，两个名字一个都没错。中间那条关系被错误地写成。"
        self.assertTrue(guard.opener(before, after))
        before = "只想让助手把照片按月份整理，弹窗却要访问整个相册。先别拿自己的照片试，建个空文件夹就够了。"
        self.assertTrue(guard.opener(before, before.replace("先别", "记得先")))
