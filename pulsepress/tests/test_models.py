"""Compatible transport simulations. No provider credential or billable call is needed."""

import json
import os
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from testing import Isolated

import db as d
import models
import providers
from main import app


class ModelConfig(Isolated):
    def setUp(self):
        super().setUp()
        self.secret = secrets.token_hex(21)
        self.env = self.enterContext(
            patch.dict(
                os.environ,
                TEXT_PROVIDER="openai",
                TEXT_MODEL="gpt-test",
                TEXT_MODELS="gpt-a,gpt-b",
                TEXT_API_KEY=self.secret,
                TEXT_USD_PER_MILLION="1.5",
                TEXT_ALT_PROVIDER="local",
                TEXT_ALT_MODEL="tiny",
                TEXT_ALT_BASE_URL="http://127.0.0.1:12345/v1",
                PULSE_ENABLE_PAID="",
                PULSE_ENABLE_LOCAL="",
            )
        )
        self.client = TestClient(app, headers={"X-Pulse": "1"})

    def limits(self, tokens=12000, cost=1):
        with d.engine.begin() as c:
            d.put(c, d.settings, dict(name="config"), value=dict(tokens=tokens, budget=cost))

    def test_settings_expose_no_key_and_dont_connect(self):
        with patch("providers.httpx.stream") as stream, patch("models._send") as post:
            status = self.client.get("/api/models")
            self.assertEqual(status.status_code, 200)
            self.assertNotIn(self.secret, status.text)
            role = status.json()["roles"][0]
            self.assertFalse(role["ready"])
            self.assertEqual(len(role["slots"]), 2)
            self.assertNotIn(self.secret, self.client.get("/api/state").text)
            self.assertIsNone(models.call("TEXT", "test", 32))
            stream.assert_not_called()
            post.assert_not_called()
        self.assertNotIn(self.secret, repr(providers.endpoint("TEXT")))

    def test_directory_get_only_and_allowlist(self):
        req = httpx.Request("GET", "https://api.openai.com/v1/models")
        response = httpx.Response(
            200, json={"data": [{"id": "gpt-a"}, {"id": "unknown-private-model"}]}, request=req
        )
        with patch("providers.httpx.stream") as method, patch("models._send") as post:
            method.return_value.__enter__.return_value = response
            r = self.client.post("/api/models/TEXT/probe", json={"slot": "primary", "model": "gpt-a"})
            self.assertEqual(r.json()["state"], "目录可见")
            self.assertEqual(r.json()["matches"], ["gpt-a"])
            self.assertNotIn("unknown-private-model", r.text)
            self.assertNotIn(self.secret, r.text)
            self.assertFalse(method.call_args.kwargs["follow_redirects"])
            self.assertEqual(method.call_args.args, ("GET", "https://api.openai.com/v1/models"))
            post.assert_not_called()
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.model_checks)), 1)
            self.assertEqual(len(d.rows(c, d.usage)), 0)
        with patch("providers.listing", return_value=(1, [])):
            self.assertEqual(providers.probe("TEXT")["state"], "目录未列出")

    def test_selection_role_isolation(self):
        def choose(slot, model):
            return self.client.post("/api/models/TEXT/select", json={"slot": slot, "model": model})

        self.assertEqual(choose("primary", "other").status_code, 400)
        self.assertEqual(choose("alternate", "tiny").status_code, 200)
        self.assertIsNone(models.options("TEXT"))
        with patch.dict(os.environ, PULSE_ENABLE_LOCAL="1"):
            self.assertTrue(models.options("TEXT").local)
            self.assertIsNone(models.options("REVIEW"))
            with patch.dict(os.environ, TEXT_ALT_BASE_URL="http://127.0.0.1:12346/v1"):
                self.assertIsNone(models.options("TEXT"))
        self.assertEqual(choose("disabled", "").status_code, 200)
        with patch.dict(os.environ, PULSE_ENABLE_PAID="1", PULSE_ENABLE_LOCAL="1"):
            self.assertIsNone(models.options("TEXT"))

    def test_endpoint_boundaries(self):
        for provider, url in [
            ("local", "http://192.168.0.1/v1"),
            ("local", "https://public.example/v1"),
            ("compatible", "http://example.org/v1"),
            ("openai", "https://example.org/v1"),
            ("compatible", "https://example.org/v1?token=value"),
            ("compatible", "https://127.0.0.1/v1"),
        ]:
            with self.subTest(url=url), patch.dict(os.environ, TEXT_PROVIDER=provider, TEXT_BASE_URL=url):
                self.assertTrue(providers.endpoint("TEXT").errors)
                with patch("providers.listing") as mock:
                    with self.assertRaises(ValueError):
                        providers.probe("TEXT")
                    mock.assert_not_called()
        for provider, host in [
            ("gemini", "generativelanguage.googleapis.com"),
            ("deepseek", "api.deepseek.com"),
        ]:
            with patch.dict(os.environ, TEXT_PROVIDER=provider):
                self.assertEqual(providers.endpoint("TEXT").host, host)

    def test_output_is_bounded_and_does_not_follow_redirects(self):
        req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
        ep = providers.endpoint("TEXT")
        for code, body in [(302, b""), (200, b"{" + b"x" * 2_000_000), (200, b"null")]:
            with self.subTest(code=code, size=len(body)), patch("models.httpx.stream") as method:
                method.return_value.__enter__.return_value = httpx.Response(code, content=body, request=req)
                with self.assertRaises((httpx.HTTPStatusError, ValueError)):
                    models._send(ep, "chat/completions", {})
                self.assertFalse(method.call_args.kwargs["follow_redirects"])
                self.assertEqual(method.call_args.args[0], "POST")
        with patch("models._send") as send:
            self.assertEqual(self.client.post("/api/models/TEXT/trial").status_code, 400)
            send.assert_not_called()

    def test_provider_errors_sanitized(self):
        for code in (401, 403, 404, 429, 503):
            req = httpx.Request("GET", "https://api.openai.com/v1/models")
            r = httpx.Response(code, text=self.secret, request=req)
            with patch(
                "providers.listing", side_effect=httpx.HTTPStatusError(self.secret, request=req, response=r)
            ):
                out = providers.probe("TEXT")
                self.assertEqual(out["status_code"], code)
                self.assertNotIn(self.secret, json.dumps(out))
        with patch("providers.listing", side_effect=httpx.ProxyError("403 " + self.secret)):
            self.assertIn("代理拒绝", providers.probe("TEXT")["detail"])
        self.assertNotIn(self.secret, self.client.get("/api/models").text)

    def test_no_billable_retry_and_breaker(self):
        self.limits()
        with (
            patch.dict(os.environ, PULSE_ENABLE_PAID="1"),
            patch("models._send", side_effect=TimeoutError(self.secret)) as mock,
        ):
            for _ in range(5):
                self.assertIsNone(models.call("TEXT", "public", 90))
            self.assertEqual(mock.call_count, 2)
            self.assertIn("连续两次失败", self.client.get("/api/models").json()["roles"][0]["blocked"])
        with d.engine.connect() as c:
            usage = d.rows(c, d.usage)
            self.assertEqual(len(usage), 2)
            self.assertGreater(sum(r["cost"] for r in usage), 0)
            self.assertNotIn(self.secret, str(d.rows(c, d.call_details)))

    def test_budget_reservations_are_serialized(self):
        self.limits(700)
        started, release = threading.Event(), threading.Event()

        def send(*args):
            started.set()
            release.wait(4)
            return {"choices": [{"message": {"content": "模拟中文回复"}}], "usage": {"total_tokens": 80}}

        with (
            patch.dict(os.environ, PULSE_ENABLE_PAID="1"),
            patch("models._send", side_effect=send) as mock,
            ThreadPoolExecutor(2) as pool,
        ):
            thread = pool.submit(models.call, "TEXT", "hello", 200)
            self.assertTrue(started.wait(3))
            try:
                self.assertIsNone(models.call("TEXT", "another", 200))
            finally:
                release.set()
            self.assertEqual(thread.result(), "模拟中文回复")
            self.assertEqual(mock.call_count, 1)
        with d.engine.connect() as c:
            self.assertEqual(d.one(c, d.usage)["tokens"], 80)
            self.assertEqual(d.one(c, d.call_details)["actual"], 80)

    def test_local_zero_fee_and_redaction(self):
        self.limits(cost=0)
        with d.engine.begin() as c:
            providers.choose(c, "TEXT", "alternate", "tiny")
        response = {
            "choices": [{"message": {"content": "<think>internal</think> 仅显示答案"}}],
            "usage": {"total_tokens": 57},
        }
        with patch.dict(os.environ, PULSE_ENABLE_LOCAL="1"), patch("models._send", return_value=response):
            self.assertEqual(models.call("TEXT", "test", 30), "仅显示答案")
            with d.engine.connect() as c:
                self.assertEqual(providers.daily(c)["cost"], 0)
                self.assertEqual(providers.daily(c)["tokens"], 57)
        with (
            patch.dict(os.environ, PULSE_ENABLE_LOCAL="1"),
            patch("models._send", return_value={"choices": [{"message": {"content": "<think>internal"}}]}),
        ):
            self.assertIsNone(models.call("TEXT", "test", 30))

    def test_cost_and_token_gates(self):
        with patch.dict(os.environ, PULSE_ENABLE_PAID="1"), patch("models._send") as mock:
            for tokens, cost in [(0, 0), (1, 1), (10000, 0), (10000, 0.000001)]:
                self.limits(tokens, cost)
                self.assertIsNone(models.call("TEXT", "test", 90))
            mock.assert_not_called()
