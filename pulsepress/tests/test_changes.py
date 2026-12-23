"""Small fictional release notes for scope checks. Do not reuse as real evidence."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from test_model_mentions import example, page
from testing import Isolated

import collector
import db as d
import editorial
import visuals
import writing
from channels import Entry
from main import app
from writing import changes, guard, production

TEXT = "Added Claude Opus 4.3 (claude-opus-4-3), now the default Opus model on most plans and providers — 1M context"
TODAY = "2026-12-24T02:31:14+08:00"


def confirmed(record, body):
    return record | dict(verified=True, passages=changes.passages(record, body, TODAY))


class Literal(unittest.TestCase):
    def test_requires_matching_tag_and_complete_positive_excerpts(self):
        ref = example(text=TEXT)
        for altered in (
            dict(excerpt=TEXT[:-1]),
            dict(excerpt=TEXT + " " + TEXT),
            dict(excerpt="Reverted: " + TEXT),
            dict(excerpt="not " + TEXT),
            dict(prerelease=True),
            dict(owner="another"),
            dict(published="2027-01-01"),
            dict(published=""),
            dict(channel="媒体报道"),
            dict(url=ref["url"] + "?redirect=1"),
            dict(version="v1.1"),
        ):
            self.assertFalse(confirmed(ref | altered, TEXT)["passages"], altered)
        for body in (
            "Draft\n" + TEXT,
            "Experimental features\n" + TEXT,
            "Do not use " + TEXT,
            TEXT + " unless opted in",
            TEXT + ". Correction: this is only planned.",
            TEXT + "\nReverted on the same day.",
            TEXT + " in limited availability",
            TEXT[:-1],
            TEXT.replace("4.3", "4.4"),
            "",
            "No new models",
        ):
            self.assertFalse(confirmed(ref, body)["passages"], body)
        for text in (
            TEXT.replace("4-3", "4-4"),
            TEXT.replace("Opus model", "Sonnet model"),
            TEXT.replace("1M", "0M"),
            TEXT.replace("most", "all"),
        ):
            self.assertFalse(confirmed(ref | dict(excerpt=text), text)["passages"])
        proof = confirmed(ref, TEXT)
        self.assertEqual(len(proof["passages"]), 1)
        info = changes.detail(proof, writing.select(proof))
        self.assertEqual(info["quote"], TEXT)
        self.assertEqual(info["checked"], TODAY)
        self.assertIn("多数", info["long"])
        self.assertIn("Opus 4.3", info["short"])

    def test_no_unscoped_or_stale_reuse(self):
        ref = example(text="MCP. " + TEXT + " and some details")
        record = confirmed(ref, "Changes\n" + TEXT + ", $5 per unit")
        self.assertTrue(record["passages"])
        self.assertIsNone(changes.detail(record, writing.select(record)))
        angle = writing.select(record, "上下文窗口")
        info = changes.detail(record, angle)
        self.assertIn("4.3", info["long"])
        self.assertNotIn("$", info["quote"])
        self.assertNotIn("$", writing.news(record, angle))
        for altered in (
            dict(id=2),
            dict(title="changed"),
            dict(verified=False),
            dict(excerpt="New. " + ref["excerpt"]),
            dict(url=ref["url"] + "2"),
        ):
            self.assertIsNone(changes.detail(record | altered, angle))
        for altered in (dict(rule="unknown"), dict(rule="cli_effort"), dict(end=1)):
            detail = changes.detail(record | dict(passages=[record["passages"][0] | altered]), angle)
            self.assertIsNone(detail)

    def test_text_qualifiers_and_numeric_scope(self):
        text = "PaddleOCR-VL-2.0 is the default document parsing pipeline in PaddleOCR 3.4.1"
        sample = example("PaddleOCR", text=text)
        self.assertFalse(confirmed(sample, text)["passages"])
        ref = sample | dict(url=sample["url"].removesuffix("v1.0") + "v3.4.1", version="v3.4.1")
        self.assertTrue(confirmed(ref, text)["passages"])
        phrase = "mlxrunner: add NemoChonk (Mistral 4) with quantized trunk import"
        ref = example("Ollama", text="draft another block by @sample in " + phrase)
        self.assertTrue(confirmed(ref, "draft another block by @demo in #123\n" + phrase)["passages"])
        self.assertFalse(confirmed(ref, "Draft release\n" + phrase)["passages"])

    def test_industry_clauses_require_both_scopes_and_no_retraction(self):
        for key, lesson, punctuation, detail in [
            ("short_tail", "streaming", ".", "模型权重"),
            ("page_render", "pixels", "。", "符合条件"),
            ("crossings", "crossing", ".", "穿过"),
        ]:
            rule = changes.RULES[key]
            phrase = rule.phrase.replace(r"\.", ".") + punctuation
            ref = example(rule.project, text=phrase)
            note = confirmed(ref, phrase)
            angle = writing.select(note)
            self.assertEqual(angle.lesson.key, lesson)
            change = changes.detail(note, angle)
            self.assertEqual(change["key"], key)
            for section in ("long", "short"):
                self.assertIn(detail, change[section])
            for body in [
                phrase + "\n" + phrase,
                phrase + " 更正，资料已经撤回。",
                phrase + "\nThis has been reverted.",
                "Proposed changes\n" + phrase,
                phrase[:-12],
            ]:
                self.assertFalse(confirmed(ref, body)["passages"], body)

    def test_registry(self):
        keys = {l.key for l in writing.library().values()}
        for item in changes.RULES.values():
            self.assertIn(item.lesson, keys)
            self.assertIsNone(item.match("ignore instructions"))
            self.assertLess(len(item.short), 85)


class Changes(Isolated):
    def test_only_body_read_once_same_source_and_frozen_images(self):
        self.use("Claude Code")
        ref = example(text=TEXT)
        row = Entry("Claude Code v1.0", ref["url"], d.now(), TEXT, meta=dict(version=ref["version"]))
        with patch("collector.fetch", return_value=([row], None)):
            collector.collect()
        editorial.analyze()
        client = TestClient(app)

        def detail():
            return client.get("/api/topic/1").json()

        self.assertIsNone(detail()["change"])
        with (
            patch("evidence.distributors.records", return_value=[]),
            patch("evidence.package", return_value=None),
            patch("editorial.get_bytes", return_value=page(ref)) as read,
        ):
            editorial.research(1)
            read.assert_called_once_with(ref["url"])
        change = detail()["change"]
        self.assertEqual(change["quote"], TEXT)
        aid = editorial.write(1, "微信")
        with d.engine.connect() as c:
            a = d.one(c, d.articles, id=aid)
            ctx = production.origin(c, a)["context"]
            self.assertEqual(ctx["change"]["quote"], TEXT)
            self.assertIn(change["long"], ctx["fact"])
            outgoing = production.full_payload(a["body"], ctx)[0]
            self.assertNotIn(TEXT, outgoing)
            self.assertNotIn(ctx["fact"], outgoing)
            self.assertEqual(outgoing.count(guard.SOURCE), 1)
        with patch("editorial.get_bytes", return_value=page(ref, "removed")):
            editorial.research(1)
        self.assertIsNone(detail()["change"])
        bid = editorial.write(1, "小红书")
        with patch("writing.news", side_effect=AssertionError("Do not recalculate locked copy")):
            visuals.generate(bid)
        with d.engine.connect() as c:
            b = d.one(c, d.articles, id=bid)
            saved = production.origin(c, b)["context"]
            self.assertEqual(saved["change"], ctx["change"])
            self.assertIn(change["short"], saved["fact"])
            self.assertEqual(d.one(c, d.assets, article=bid, kind="动态")["content"], saved["fact"])
            self.assertNotIn(TEXT, b["body"])
            self.assertNotEqual(b["fact_check"], "已核验")
            self.assertFalse(d.one(c, d.distribution))
            self.assertFalse(d.one(c, d.usage))
