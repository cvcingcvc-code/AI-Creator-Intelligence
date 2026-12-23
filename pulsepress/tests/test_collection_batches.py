"""Per-collection evidence. Network calls here are deterministic doubles."""

import threading
import time
from datetime import datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from testing import Isolated

import collection_history as ch
import collector
import db as d
import jobs
from catalog import ORIGINAL_FEEDS
from main import app
from webread import Document, ReadError


def success(source):
    name = source["name"]
    return [
        (
            name + " model context window",
            "https://example.org/m/" + str(source["id"]),
            d.now(),
            "AI model example",
            None,
        )
    ], None


def failure(s, code, status=None):
    s["_report"] = {"code": code, "attempts": [{"host": "example.org", "http": status, "error": code}]}
    return [], "Synthetic error"


class Batches(Isolated):
    def setUp(self):
        super().setUp()
        self.c = TestClient(app, headers={"X-Pulse": "1"})

    def data(self, path=""):
        r = self.c.get("/api/collections" + path)
        self.assertEqual(r.status_code, 200)
        return r.json()

    def queue(self, scope, expected=200):
        response = self.c.post("/api/run", json=dict(kind=scope))
        self.assertEqual(expected, response.status_code, response.content)
        return response.json().get("id")

    def test_scopes_windows_and_changes(self):
        self.use("Ollama", "Hugging Face", "OpenAI")

        def first(source):
            if source["name"] == "Hugging Face":
                source["_report"] = {"fallback": True, "primary": {"code": "proxy_denied", "reason": "proxy"}}
            if source["name"] == "OpenAI":
                return failure(source, "proxy_denied", 403)
            return success(source)

        with patch("collector.fetch", side_effect=first):
            collector.collect()
        before = self.data("/1")
        self.assertEqual(before["current"]["summary"]["backup"], 1)
        self.assertEqual(before["notes"][0]["count"], 2)
        self.assertEqual(before["notes"][0]["backup"], 1)
        self.assertEqual(before["changes"], {"首次对照": 3})
        with patch("collector.fetch", side_effect=success):
            collector.collect(1)
        self.assertEqual(self.data("/2")["current"]["scope"], ch.SINGLE)

        def changed(source):
            if source["name"] == "Ollama":
                return failure(source, "timeout")
            return success(source)

        with patch("collector.fetch", side_effect=changed):
            collector.collect()
        comparison = self.data("/3")
        self.assertEqual(comparison["previous"]["id"], 1)
        self.assertEqual(comparison["changes"], {"转为失败": 1, "主地址恢复": 1, "恢复可用": 1})
        self.assertEqual(self.data("?scope=全量采集")["total"], 2)
        self.assertEqual(self.data()["temporary"], 1)
        job = self.queue(ch.RECOVERY)
        with patch("collector.fetch", side_effect=success) as get:
            jobs.work()
            self.assertEqual(get.call_count, 1)
            self.assertEqual(get.call_args.args[0]["name"], "Ollama")
        retry = self.data("/4")
        self.assertEqual(retry["current"]["job"], job)
        self.assertEqual(retry["changes"], {"恢复可用": 1})
        self.assertEqual(self.data()["temporary"], 0)
        self.queue(ch.RECOVERY, 400)
        with d.engine.begin() as c:
            c.execute(d.sources.update().where(d.sources.c.name == "Hugging Face").values(enabled=False))
        with patch("collector.fetch", side_effect=success):
            collector.collect()
        self.assertEqual(self.data("/5")["excluded"], ["Hugging Face"])
        self.assertEqual(self.data("/3"), comparison)
        self.assertEqual(self.c.get("/api/collections/101").status_code, 400)

    def test_original_public_group_excludes_custom_search_and_new_enables(self):
        self.use(*ORIGINAL_FEEDS, "Ollama", "Brave Search")
        with d.engine.begin() as c:
            d.add(
                c,
                d.sources,
                name="OpenAI",
                url="https://example.org/rss?discard=private",
                kind="custom",
                trust=8,
                enabled=True,
            )
        self.assertEqual(self.data()["initial"], 13)
        job = self.queue(ch.INITIAL)
        with d.engine.begin() as c:
            c.execute(d.sources.update().where(d.sources.c.name == "OpenAI").values(enabled=False))
        with patch("collector.fetch", side_effect=success) as mock:
            jobs.work()
        self.assertEqual(mock.call_count, 12)
        checked = self.data("/1")
        self.assertEqual(checked["current"]["job"], job)
        self.assertEqual(checked["current"]["scope"], ch.INITIAL)
        self.assertTrue(all(row["original"] for row in checked["items"]))
        self.assertNotIn("discard", str(checked))

    def test_manual_recovery_does_not_send_private_parameters_or_retry_rate_limits(self):
        self.use("OpenAI", "Brave Search", "IT之家", "NVIDIA", "Microsoft AI")
        with d.engine.begin() as c:
            d.add(
                c,
                d.sources,
                name="测试订阅",
                url="https://example.org/feed?discard=private",
                kind="custom",
                trust=8,
                enabled=True,
            )

        def failed(source):
            if source["kind"] == "custom":
                return failure(source, "http", 503)
            if source["name"] == "IT之家":
                return failure(source, "blocked", 403)
            if source["name"] == "NVIDIA":
                return failure(source, "rate_limit", 429)
            if source["name"] == "Microsoft AI":
                return failure(source, "not_found", 404)
            return failure(source, "network" if source["kind"] == "search" else "proxy_denied", 403)

        with patch("collector.fetch", side_effect=failed), self.assertRaises(ValueError):
            collector.collect()
        self.assertEqual(self.data()["temporary"], 1)
        self.assertEqual(self.data("/1")["current"]["summary"]["failed"], 6)
        self.assertNotIn("discard", str(self.data("/1")))
        self.queue(ch.RECOVERY)
        with patch("collector.fetch", side_effect=success) as get:
            jobs.work()
            self.assertEqual(get.call_count, 1)
            self.assertEqual(get.call_args.args[0]["kind"], "custom")

    def test_bounded_retry_and_limited_endpoints(self):
        self.use("Ollama")
        reply = b'[{"tag_name":"v3","html_url":"https://github.com/ollama/ollama/releases/tag/v3","published_at":"2025-11-01T00:00:00Z"}]'

        def get(reader, url, **kwargs):
            if not reader.attempts:
                reader.attempts.append(dict(host="api.github.com", http=503, error="http"))
                raise ReadError("http", "HTTP 503")
            reader.attempts.append(dict(host="api.github.com", http=200))
            return Document(reply, url, 200, {})

        with patch("webread.Reader.get", new=get), patch("collector.time.sleep") as pause:
            collector.collect()
        pause.assert_called_once()
        result = self.data("/1")
        self.assertEqual(result["current"]["summary"]["recovered_on_retry"], 1)
        self.assertEqual(len(result["items"][0]["attempts"]), 2)
        until = (datetime.now(d.TZ) + timedelta(minutes=10)).isoformat()
        with patch("webread.Reader.get", side_effect=ReadError("http", "HTTP 503", until)) as call:
            for _ in range(2):
                with self.assertRaises(ValueError):
                    collector.collect()
        call.assert_called_once()
        self.assertEqual(self.data("/3")["items"][0]["code"], "retry_after")
        self.assertEqual(self.data()["temporary"], 0)

    def test_host_limit_and_cooldown_controls(self):
        high = active = 0
        lock = threading.Lock()
        self.use("Claude Code", "Ollama", "OpenAI Codex", "Dify", "AutoGen", "Gemini CLI")

        def observe(s):
            nonlocal high, active
            with s["_guard"]("api.github.com"):
                with lock:
                    active += 1
                    high = max(high, active)
                time.sleep(0.01)
                with lock:
                    active -= 1
                return success(s)

        with patch("collector.fetch", side_effect=observe):
            collector.collect()
        self.assertLessEqual(high, 2)
        until = (datetime.now(d.TZ) + timedelta(minutes=10)).isoformat()
        with patch("webread.Reader.get", side_effect=ReadError("rate_limit", "HTTP 429", until)) as get:
            with self.assertRaises(ValueError):
                collector.collect(1)
            with self.assertRaises(ValueError):
                collector.collect(2, force=True)
        get.assert_called_once()
        self.assertEqual(self.data("/3")["items"][0]["until"], until)

    def test_bad_row_cannot_erase_another_subscription_or_poison_match_index(self):
        self.use("Ollama", "Claude Code", "OpenAI Codex")

        def mixed(source):
            rows, _ = success(source)
            if source["name"] == "Claude Code":
                rows = success({"id": 3, "name": "OpenAI Codex"})[0] + [
                    (object(), "https://example.org/bad", None, "", None)
                ]
            return rows, None

        with patch("collector.fetch", side_effect=mixed):
            collector.collect()
        data = self.data("/1")
        self.assertEqual(data["current"]["summary"]["added"], 2)
        self.assertEqual(data["current"]["summary"]["problems"], {"条目格式错误": 1})
        with d.engine.begin() as c:
            self.assertEqual(len(d.rows(c, d.raw)), 2)
            self.assertEqual(sorted(x["source"] for x in d.rows(c, d.observations)), [1, 3])
            self.assertFalse(c.exec_driver_sql("PRAGMA foreign_key_check").all())

    def test_unexpected_batch_error_rolls_back_all_savepoints(self):
        self.use("Ollama", "Claude Code")
        with (
            patch("collector.fetch", side_effect=success),
            patch("collection_history.save", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            collector.collect()
        with d.engine.connect() as c:
            for table in [d.batches, d.raw, d.source_checks, d.events, d.observations]:
                self.assertEqual(d.rows(c, table), [])

    def test_alternate_cooldown_does_not_block_primary_of_other_subscriptions(self):
        self.use("Ollama", "Claude Code")
        until = (datetime.now(d.TZ) + timedelta(minutes=4)).isoformat()

        def read(reader, url, **kwargs):
            if url.startswith("https://api.github.com"):
                reader.attempts.append(dict(host="api.github.com", http=404, error="not_found"))
                raise ReadError("not_found", "HTTP 404")
            reader.attempts.append(dict(host="github.com", http=429, error="rate_limit"))
            raise ReadError("rate_limit", "HTTP 429", until)

        with patch("webread.Reader.get", new=read), self.assertRaises(ValueError):
            collector.collect(1)
        with patch("webread.Reader.get", side_effect=ReadError("blocked", "HTTP 403")) as get:
            with self.assertRaises(ValueError):
                collector.collect()
            get.assert_called_once()
        with d.engine.connect() as c:
            limiter = collector.BatchLimiter(ch.latest(c))
        self.assertIsNone(limiter.wait_until("api.github.com"))
        self.assertEqual(limiter.wait_until("github.com"), until)
        reader = collector.Reader()
        reader.guard = limiter.guard
        with patch("webread.httpx.stream") as stream, self.assertRaises(ReadError):
            reader.get("https://github.com/ollama/ollama/releases.atom")
        stream.assert_not_called()
