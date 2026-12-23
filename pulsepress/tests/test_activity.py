"""Synthetic counter readings for deterministic checks. No external requests or user data."""

import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from testing import Isolated

import activity
import collector
import db as d
import editorial
import scoring
from catalog import CATALOG
from main import app
from webread import Document, ReadError

LINK = "https://github.com/ollama/ollama/releases/tag/v9"
PUB = "2026-09-05T01:00:00Z"


def release(n, identifier=9):
    counts = dict.fromkeys(activity.REACTIONS, 0)
    counts.update(total_count=n, heart=n)
    return dict(
        id=identifier,
        html_url=LINK,
        tag_name="v9",
        published_at=PUB,
        body="Local inference for synthetic tests",
        reactions=counts,
    )


def thread(n, identifier):
    return dict(
        objectID=str(identifier), title="Local LLM test", url=LINK, created_at=PUB, points=n, num_comments=3
    )


class Parsers(unittest.TestCase):
    def test_reconciliation(self):
        raw = release(7)["reactions"]
        self.assertEqual(activity.reactions(raw), (7, {k: raw[k] for k in activity.REACTIONS}))
        for extra in [dict(heart="7"), dict(heart=4), dict(eyes=False), dict(laugh=-1)]:
            self.assertEqual(activity.reactions(raw | extra), (7, None))
        self.assertEqual(activity.reactions(dict(total_count=0)), (0, None))
        for val in (False, None, 1.5, -1, 2**31, "200"):
            self.assertEqual(activity.reactions(dict(total_count=val)), (None, None))

    def test_timestamp_weights_are_bounded_and_the_same_read_is_not_summed(self):
        clock = datetime.now(d.TZ)

        def sample(age):
            return dict(
                heat=50,
                metric=activity.METRICS["github"],
                kind="github",
                url=LINK,
                observed=(clock - timedelta(hours=age)).isoformat(),
            )

        score, reason, signals = scoring.attention([sample(0), sample(0), sample(72)], clock)
        self.assertEqual(score, 1)
        self.assertIn("同一事件取最高值", reason)
        self.assertEqual(len(signals), 3)
        score, reason, _ = scoring.attention([sample(72)], clock)
        self.assertEqual(score, 0.5)
        self.assertIn("超过 48 小时", reason)
        for value in [sample(-3), sample(170), sample(0) | dict(heat=True), sample(0) | dict(observed="")]:
            self.assertEqual(scoring.attention([value], clock), (0, "数据不足", []))
        self.assertEqual(scoring.attention([sample(0) | dict(heat=0)], clock)[2][0]["value"], 0)

    def test_only_registered_identity_and_thread(self):
        def src(k):
            return next(v for v in CATALOG.values() if v.name == k)

        details = dict(heat=71, metric=activity.METRICS["github"], version="v9", release_id=44)
        for name, link, extra in [
            ("Claude Code", LINK, {}),
            ("Ollama", LINK, dict(version="v2")),
            ("Ollama", LINK, dict(release_id=True)),
            ("Ollama", LINK, dict(metric="关注")),
            ("Ollama", LINK.replace("github.com", "example.org"), {}),
            ("Ollama", LINK, dict(release_id=0)),
            ("OpenAI", LINK, {}),
        ]:
            self.assertIsNone(activity.measurement(src(name), link, details | extra))
        details.update(metric=activity.METRICS["hn"], via="https://news.ycombinator.com/item?id=432&x=4")
        self.assertIsNone(activity.measurement(src("Hacker News"), LINK, details))


class Results(Isolated):
    def setUp(self):
        super().setUp()
        self.use("Ollama")
        self.now = datetime.now(d.TZ).replace(microsecond=0)

    def fetch(self, data, age=1):
        def read(url, **kwargs):
            return Document(json.dumps(data).encode(), url, 200, {"etag": "demo"})

        with patch("webread.Reader.get", side_effect=read):
            collector.collect(force=True)
        with d.engine.begin() as c:
            check = c.scalar(d.sa.select(d.sa.func.max(d.source_checks.c.id)))
            dt = (self.now - timedelta(seconds=age)).isoformat(timespec="seconds")
            c.execute(
                d.activity_samples.update().where(d.activity_samples.c.check_id == check).values(created=dt)
            )

    def board(self, **kw):
        with d.engine.connect() as c:
            return activity.overview(c, clock=self.now, **kw)

    def test_windows_score_and_pinned_history(self):
        self.fetch([release(0)], age=5 * 86400)
        self.fetch([release(11)], age=2 * 86400)
        self.fetch([release(9)])
        editorial.analyze()
        api = TestClient(app)
        one = self.board(days=1)
        self.assertEqual(one["stats"]["单次"], 1)
        self.assertIsNone(one["items"][0]["delta"])
        week = self.board(days=7, q="ollAMA")
        self.assertEqual(week["stats"]["增加"], 1)
        self.assertEqual(week["items"][0]["delta"], 9)
        self.assertEqual(self.board(direction="减少")["items"], [])
        self.assertEqual(self.board(industry="不存在的行业")["total"], 0)
        self.assertEqual(self.board(kind="hn")["total"], 0)
        self.assertEqual(self.board(industry="开源项目")["total"], 1)
        self.assertEqual(self.board(page=100)["page"], 1)
        record = one["items"][0]
        tid = record["topic"]
        topic = api.get(f"/api/topic/{tid}").json()
        self.assertEqual(topic["event"]["analysis"]["signals"][0]["value"], 9)
        self.assertEqual(topic["activity"][0]["samples"], 3)
        self.assertEqual(topic["activity"][0]["delta"], 9)
        self.assertEqual(len(topic["event"]["analysis"]["signals"]), 1)
        self.fetch([release(1)], age=0)
        self.assertEqual(self.board(days=1)["items"][0]["delta"], -8)
        path = f"/api/activity/{record['id']}?days=1&until={record['until']}"
        old = api.get(path).json()
        self.assertEqual(old["total"], 1)
        self.assertEqual(old["items"][0]["value"], 9)
        self.assertEqual(old["items"][0]["batch"], 3)
        self.assertEqual(api.get("/api/activity?days=2").status_code, 422)
        self.assertEqual(api.get("/api/activity?kind=any").status_code, 422)
        self.assertEqual(api.get("/api/activity/99999").status_code, 404)

    def test_no_points_from_cache_or_failure(self):
        self.fetch([release(0)])
        with patch("webread.Reader.get", return_value=Document(b"", LINK, 304, {})):
            collector.collect()
        with (
            patch("webread.Reader.get", side_effect=ReadError("blocked", "HTTP 403")),
            self.assertRaises(ValueError),
        ):
            collector.collect()
        self.fetch([release(None)])
        self.fetch([release(3, identifier=None)])
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.source_checks)), 5)
            self.assertEqual(len(d.rows(c, d.activity_samples)), 1)
            self.assertEqual(d.one(c, d.activity_samples)["value"], 0)
            self.assertEqual(d.one(c, d.raw)["heat"], 3)

    def test_release_id_reused_tag_and_duplicate_rows(self):
        self.fetch([release(1), release(1)], 100)
        self.fetch([release(5), release(6)], 80)
        self.fetch([release(9, identifier=30)], 60)
        self.fetch([release(8, identifier=30)], 60)
        r = self.board()
        self.assertEqual(r["stats"]["单次"], 2)
        self.assertEqual(sum(x["samples"] for x in r["items"]), 3)
        self.assertTrue(all(x["delta"] is None for x in r["items"]))
        self.fetch([release(8, identifier=30)], 40)
        self.assertEqual(self.board()["items"][0]["delta"], -1)

    def test_same_article_different_hn_threads(self):
        self.use("Hacker News")
        self.fetch(dict(hits=[thread(2, 41), thread(8, 42)]), 60)
        self.fetch(dict(hits=[thread(7, 41), thread(8, 42)]), 40)
        editorial.analyze()
        res = self.board(kind="hn")
        self.assertEqual(res["total"], 2)
        self.assertEqual([x["delta"] for x in res["items"]], [5, 0])
        self.assertEqual([x["comments"] for x in res["items"]], [3, 3])
        self.assertTrue(res["items"][0]["url"].endswith("id=41"))
        self.assertEqual(self.board()["total"], 0)
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.events)), 1)
            self.assertEqual(len(d.rows(c, d.activity_samples)), 4)
            self.assertEqual(len(d.rows(c, d.observations)), 1)
            self.assertFalse(c.exec_driver_sql("PRAGMA foreign_key_check").all())

    def test_late_batch_failure_rolls_back(self):
        with patch("collection_history.save", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.fetch([release(9)])
        with d.engine.connect() as c:
            for table in (d.observations, d.raw, d.activity_samples, d.source_checks):
                self.assertIsNone(d.one(c, table))
