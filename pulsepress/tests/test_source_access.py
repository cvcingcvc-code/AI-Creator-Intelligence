"""Replay public source statuses with synthetic data on SQLite. Never a live access report."""

from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from testing import Isolated

import collection_history as batches
import collector
import db as d
from catalog import PROVIDER_FEEDS
from main import app
from webread import Document, ReadError


class Access(Isolated):
    def setUp(self):
        super().setUp()
        self.client = TestClient(app)
        self.use(*(s.name for s in PROVIDER_FEEDS))

    def status(self):
        with patch(
            "webread.Reader.get", side_effect=AssertionError("No live requests during diagnostics")
        ) as read:
            r = self.client.get("/api/source-access")
        read.assert_not_called()
        self.assertEqual(r.status_code, 200)
        return r.json()

    def add(self, c, name, code="proxy_denied", *, state="失败", http=403, qualified=0, **details):
        source = d.one(c, d.sources, name=name)
        attempts = [dict(host=urlsplit(source["url"]).hostname, http=http, error=code)]
        details.setdefault("attempts", attempts)
        return d.add(
            c,
            d.source_checks,
            source=source["id"],
            code=code,
            state=state,
            status_code=http,
            qualified=qualified,
            details=details,
            host=attempts[0]["host"],
        )

    def test_allowlist_only_eligible_proxy_responses(self):
        status = self.status()
        self.assertEqual(status["checked"], 0)
        self.assertEqual(status["enabled"], 13)
        self.assertEqual(len(status["items"]), 13)
        with d.engine.begin() as c:
            self.add(c, "OpenAI")
            self.add(c, "NVIDIA", code="blocked")
            self.add(c, "Google AI", code="rate_limit", http=429, state="等待限流")
            self.add(c, "Microsoft AI", code="proxy", http=502)
            self.add(c, "量子位", code="address", http=None)
            self.add(c, "Anthropic News", code="empty", http=200, state="无匹配")
            self.add(
                c,
                "arXiv · AI",
                attempts=[
                    dict(host="rss.arxiv.org", http=403, error="proxy_denied"),
                    dict(host="export.arxiv.org", http=403, error="proxy_denied"),
                    dict(host="unknown.example", http=403, error="proxy_denied"),
                    dict(host="export.arxiv.org", http=403, error="proxy_denied"),
                ],
                fallback=True,
                primary={"code": "proxy_denied"},
            )
            self.add(c, "DeepMind", attempts=[dict(host="deepmind.google", error="proxy_denied", http=503)])
            self.add(c, "IT之家", samples=["https://internal.example/path?q=private"])
            c.execute(d.sources.update().where(d.sources.c.name == "IT之家").values(enabled=False))
            d.add(c, d.sources, name="OpenAI", url="https://custom.example/news", kind="custom", enabled=True)
        access = self.status()
        self.assertEqual(access["enabled"], 12)
        self.assertEqual(access["no_data"], 8)
        self.assertEqual(access["proxy_hosts"], ["export.arxiv.org", "openai.com", "rss.arxiv.org"])
        self.assertNotIn(".example", str(access))
        self.assertNotIn("private", str(access))

    def test_alternate_and_verified_recovery(self):
        with d.engine.begin() as c:
            self.add(c, "OpenAI")
            self.add(c, "OpenAI", code="ok", state="正常", http=200, qualified=3)
            self.add(c, "Anthropic News")
            self.add(c, "Anthropic News", code="unchanged", state="未变化", http=304, qualified=1)
            self.add(c, "Microsoft AI")
            self.add(c, "Microsoft AI", code="filtered", state="无匹配", http=200, qualified=0)
        access = self.status()
        self.assertEqual(access["proxy_hosts"], [])
        self.assertEqual(access["checked"], 3)
        self.assertEqual(access["direct"], 2)
        self.assertEqual(access["recovered"], 1)
        self.assertEqual([r["name"] for r in access["items"] if r["recovered"]], ["OpenAI"])
        self.use("Hugging Face")

        def reply(reader, url, **opts):
            if urlsplit(url).hostname == "huggingface.co":
                reader.attempts.append(dict(host="huggingface.co", http=403, error="proxy_denied"))
                raise ReadError("proxy_denied", "Synthetic error")
            reader.attempts.append(dict(host="raw.githubusercontent.com", http=200))
            return Document(b"", url, 200, {})

        with (
            patch("webread.Reader.get", reply),
            patch(
                "channels.hf_posts",
                return_value=[
                    collector.channels.Entry(
                        "Synthetic post", "https://huggingface.co/blog/sample", d.now(), "Study"
                    )
                ],
            ),
        ):
            collector.collect()
        access = self.status()
        self.assertEqual(access["backup"], 1)
        self.assertEqual(access["direct"], 0)
        self.assertEqual(access["proxy_hosts"], ["huggingface.co"])
        row = next(r["latest"] for r in access["items"] if r["enabled"])
        self.assertEqual((row["http"], row["alternate_http"]), (403, 200))
        self.assertEqual(row["alternate_host"], "raw.githubusercontent.com")
        self.assertEqual(row["qualified"], 1)

    def test_original_scope_public_formats(self):
        # One small fixture per adapter, to exercise readiness when the environment changes.
        self.use(*(s.name for s in PROVIDER_FEEDS), "Ollama")

        def reply(reader, url, **opts):
            spec = next(s for s in PROVIDER_FEEDS if s.url == url)
            host = urlsplit(url).hostname
            reader.attempts.append(dict(host=host, http=200))
            if spec.kind == "news":
                body = '<a href="/news/test"><time datetime="2026-01-01"></time>Example public AI product</a>'
            elif spec.kind == "hn":
                body = '{"hits":[{"objectID":1234,"title":"AI test example","created_at":"2026-01-01","points":4}]}'
            else:
                target = (
                    "https://arxiv.org/abs/2601.00001"
                    if "arXiv" in spec.name
                    else "https://" + host + "/example"
                )
                body = f'<rss version="2.0"><channel><item><title>AI model test for {host}</title><link>{target}</link><description>Example product</description><pubDate>Wed, 01 Jan 2025 02:30:00 GMT</pubDate></item></channel></rss>'
            return Document(body.encode(), url, 200, {})

        with d.engine.connect() as c:
            selection = batches.group(c, batches.INITIAL)
        with patch("webread.Reader.get", reply):
            collector.collect(force=True, scope=batches.INITIAL, source_ids=selection)
        access = self.status()
        self.assertEqual(access["direct"], len(PROVIDER_FEEDS))
        self.assertTrue(all(r["latest"]["qualified"] == 1 for r in access["items"]))
        self.assertFalse(access["recovered"])
        self.assertFalse(access["proxy_hosts"])
