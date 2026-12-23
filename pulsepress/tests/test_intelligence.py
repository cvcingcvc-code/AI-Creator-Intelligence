"""Synthetic parser, clustering and scoring fixtures. Never used as online results."""

import secrets
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from testing import Isolated

import collector
import db as d
import editorial
import evidence
import monitor
import radar
import scoring
from catalog import CATALOG
from channels import Entry, clean, parse
from correlate import Index, cues, make_features
from webread import Document, Reader, ReadError, article_url, public_url


def feature(title, meta=None):
    return make_features("sample", title, "https://example.org/data", "", meta or {})


class Clustering(unittest.TestCase):
    def compare(self, a, b, lag=1):
        index = Index()
        clock = datetime(2026, 1, 1)
        index.add(7, feature(a), clock.isoformat())
        match = index.match(feature(b), (clock + timedelta(days=lag)).isoformat())
        return match and match.event

    def test_bilingual(self):
        for a, b in [
            ("OpenAI releases GPT-5.2", "OpenAI 发布 GPT-5.2"),
            ("Google launches Gemini 3.5 Pro", "谷歌推出 Gemini 3.5 Pro"),
            ("NVIDIA unveils Blackwell GPU", "英伟达推出 Blackwell GPU"),
            ("Alibaba open-sources Qwen3-32B", "通义千问 Qwen3-32B 正式开源"),
            ("Anthropic raises $2 billion", "Anthropic 完成20亿美元融资"),
            ("OpenAI cuts GPT-5 prices by 50%", "OpenAI 宣布 GPT-5 降价 50%"),
        ]:
            with self.subTest(a=a, b=b):
                self.assertEqual(self.compare(a, b), 7)
                self.assertEqual(self.compare(b, a), 7)

    def test_conflict(self):
        for a, b in [
            ("OpenAI releases GPT-5.2", "OpenAI 发布 GPT-5.3"),
            ("Google launches Gemini 3.5 Pro", "谷歌推出 Gemini 3.5 Flash"),
            ("OpenAI releases GPT-5", "OpenAI 否认发布 GPT-5"),
            ("OpenAI releases GPT-5", "OpenAI 将发布 GPT-5"),
            ("OpenAI releases GPT-5", "OpenAI 宣布 GPT-5 降价"),
            ("Google launches Gemini 3 image generator", "谷歌发布 Gemini 3 语音助手"),
            ("Anthropic raises $2 billion", "Anthropic 完成20亿元融资"),
            ("Anthropic raises $2 billion", "Anthropic 完成30亿美元融资"),
            ("OpenAI cuts GPT-5 prices by 50%", "OpenAI 宣布 GPT-5 涨价50%"),
            ("产品更新", "产品更新"),
            ("Release notes", "Release notes"),
        ]:
            with self.subTest(a=a, b=b):
                self.assertIsNone(self.compare(a, b))
        self.assertIsNone(self.compare("OpenAI releases GPT-5.2", "OpenAI 发布 GPT-5.2", 12))
        self.assertFalse(cues("market is growing")["actions"])

    def test_history_papers_and_versions(self):
        index = Index()
        a = make_features("OpenAI Python", "sdk", "https://example.org/v1", "", {"version": "v1.2.3"})
        index.add(1, a, "2020-01-01")
        for i in range(800):
            index.add(i + 10, feature(f"Another unrelated launch {i}"), "2021-03-05")
        b = make_features("OpenAI Python · PyPI", "登记", "https://example.org/pkg", "", {"version": "1.2.3"})
        self.assertEqual(index.match(b, "2026-10-01").event, 1)
        b = make_features("OpenAI Codex", "登记", "https://example.org/pkg", "", {"version": "1.2.3"})
        self.assertIsNone(index.match(b, "2026-10-01"))
        index.add(4, feature("A new paper", {"paper_id": "2612.01234"}), "2025-12-01")
        paper = make_features("作者", "论文更新", "https://arxiv.org/abs/2612.01234v2", "", {})
        self.assertEqual(index.match(paper, "2026-10-01").event, 4)
        self.assertEqual(
            article_url("http://arxiv.org/pdf/2612.01234v2.pdf?utm_source=z"),
            "https://arxiv.org/abs/2612.01234v2",
        )

    def test_summary_keeps_comparisons_but_removes_markup(self):
        for text in [
            "工具升级到版本 >=0.8.8,<0.9。检查版本 >1 的情况。",
            "min &gt;=1, &lt;2 and size &gt; 3",
            "duration < 2 ms and coverage > 3",
        ]:
            cleaned = clean("<p class='note'>" + text + "</p> <!--foo--> <style>static</style>")
            self.assertEqual(cleaned, text.replace("&gt;", ">").replace("&lt;", "<"))
        self.assertEqual(clean("x<br/>y <script type='text/javascript'>ignored"), "x y")

    def test_links_and_tag_boundaries(self):
        for url in [
            "https://localhost/a",
            "https://10.0.0.1",
            "https://[::1]",
            "http://public.example/a",
            "https://user:" + secrets.token_hex(8) + "@example.com",
            "https://example.com:9000",
        ]:
            with self.assertRaises(ValueError):
                public_url(url)
        self.assertEqual(
            public_url("https://EXAMPLE.ORG/x/?id=7&utm_source=Test#post"), "https://example.org/x?id=7"
        )
        self.assertEqual(
            clean("Use [the example](https://example.org/x) <script>unsafe</script>"), "Use the example"
        )
        labels, _ = collector.classify(
            "AI research and storage", [dict(name="检索", terms=["rag", "search"])]
        )
        self.assertNotIn("检索", labels)


def by_name(name):
    return next(s for s in CATALOG.values() if s.name == name)


class Adapters(unittest.TestCase):
    def test_atom_time_not_publication(self):
        src = by_name("PaddleOCR")
        feed = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>v1</title><link href="https://github.com/PaddlePaddle/PaddleOCR/releases/tag/v1"/><updated>2025-01-01T00:00:00Z</updated></entry></feed>'
        rows = list(parse(src, Document(feed, src.url, 200, {}), Reader()))
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0].published)
        self.assertEqual(rows[0].meta["time_label"], "条目更新时间")

    def test_proxy_is_not_upstream(self):
        src = by_name("Hugging Face")
        data = dict(name=src.name, url=src.url)
        with (
            patch(
                "webread.Reader.get",
                side_effect=[
                    ReadError("proxy_denied", "代理拒绝连接 (403)"),
                    Document(b"", src.alternatives[0], 200, {}),
                ],
            ),
            patch(
                "channels.hf_posts",
                return_value=[Entry("A sample", "https://huggingface.co/blog/test", None, "")],
            ),
        ):
            rows, err = collector.fetch(data)
        self.assertFalse(err)
        self.assertTrue(data["_report"]["fallback"])
        self.assertEqual(data["_report"]["primary"]["code"], "proxy_denied")
        self.assertEqual(len(rows), 1)
        with patch("webread.Reader.get", side_effect=ReadError("blocked", "HTTP 403")) as mock:
            self.assertEqual(collector.fetch(data)[1], "HTTP 403")
            self.assertEqual(mock.call_count, 1)

    def test_rate_limit(self):
        src = by_name("Ollama")
        data = dict(name=src.name, url=src.url)
        with patch("webread.Reader.get", side_effect=ReadError("rate_limit", "HTTP 429")) as mock:
            collector.fetch(data)
            data["_previous"] = data["_report"]
            collector.fetch(data)
            self.assertEqual(mock.call_count, 1)
            self.assertEqual(data["_report"]["code"], "rate_limit")

    def test_metadata_match_requires_canonical_tag(self):
        r = dict(name="Ollama", version="v1", url="https://github.com/ollama/ollama/releases/tag/v1")
        self.assertFalse(
            evidence.github_release(r, lambda _: b"<title>Release v1 - ollama/ollama</title>v1")[1]
        )
        mismatch = b'<title>Release v1 - ollama/ollama</title><meta property="og:url" content="/ollama/ollama/releases/tag/v10">'
        self.assertFalse(evidence.github_release(r, lambda _: mismatch)[1])
        self.assertTrue(evidence.github_release(r, lambda _: mismatch.replace(b"v10", b"v1"))[1])


class Sources(Isolated):
    def test_ownership_and_independent_records(self):
        self.use("OpenAI", "TechCrunch AI", "AI Search · 新闻索引")
        day = d.now()
        url = "https://openai.com/example"

        def fetch(source):
            if source["name"] == "OpenAI":
                return [
                    Entry(
                        "OpenAI releases GPT-5.2",
                        url,
                        day,
                        "Primary product announcement for the synthetic test with version and example.",
                    )
                ], None
            if source["name"] == "TechCrunch AI":
                return [
                    Entry(
                        "OpenAI 发布 GPT-5.2",
                        "https://techcrunch.com/news/test",
                        day,
                        "这是用于离线测试的独立报道样本，它提供了完全不同的摘要和出处，用来检查新闻来源的归属与线索数量。",
                    )
                ], None
            return [
                Entry(
                    "duplicate listing",
                    url + "?utm_source=reader",
                    None,
                    "no verification",
                    123456,
                    {"listed_source": "OpenAI", "metric": "GitHub 版本表态数"},
                )
            ], None

        with patch("collector.fetch", side_effect=fetch):
            collector.collect()
            collector.collect()
        editorial.analyze()
        editorial.analyze()
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.raw)), 2)
            self.assertEqual(len(d.rows(c, d.events)), 1)
            self.assertEqual(len(d.rows(c, d.observations)), 3)
            self.assertEqual(len(d.rows(c, d.scores)), 1)
            self.assertEqual(len(d.rows(c, d.source_checks)), 6)
            e = d.one(c, d.events)
            a = e["analysis"]
            self.assertEqual(a["coverage"]["owners"], ["OpenAI", "TechCrunch"])
            self.assertEqual(a["coverage"]["candidates"], ["TechCrunch"])
            self.assertEqual(a["coverage"]["indirect"], 1)
            self.assertEqual(a["attention"], "数据不足")
            self.assertEqual(radar.matches(c, q="duplicate listing")["total"], 1)
            self.assertEqual(radar.matches(c, evidence="多方报道")["total"], 1)
            self.assertEqual(radar.matches(c, evidence="仅线索")["total"], 0)
            self.assertEqual(len(monitor.overview(monitor.metadata(c))["publishers"]), 2)

    def test_same_owner_mirrors_and_recency(self):
        self.use("OpenAI Python", "OpenAI Python · PyPI")
        stamp = d.now()

        def fetch(src):
            name = src["name"]
            suffix = "v1.2" if name == "OpenAI Python" else "1.2"
            return [
                Entry(
                    name + " 发布 " + suffix,
                    "https://example.org/" + suffix,
                    stamp,
                    "A detailed synthetic SDK tool entry for the test case with a stable version and no metrics.",
                    None,
                    {"version": suffix},
                )
            ], None

        with patch("collector.fetch", side_effect=fetch):
            collector.collect()
        editorial.analyze()
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.events)), 1)
            self.assertEqual(len(d.rows(c, d.raw)), 2)
            stats = d.one(c, d.events)["analysis"]["coverage"]
            self.assertEqual(stats["owners"], ["OpenAI"])
            self.assertEqual(stats["copies"], 1)
            self.assertEqual(len(monitor.overview(monitor.metadata(c))["publishers"]), 1)
        clock = datetime.now(d.TZ)
        value, reason, _ = scoring.recency(
            dict(published=None, time_hint=d.now()[:10], time_label="目录收录日"), clock
        )
        self.assertLessEqual(value, 0.25)
        self.assertIn("非原始发布日期", reason)
        value, _, _ = scoring.recency(
            dict(published=(clock + timedelta(days=1)).date().isoformat(), time_label=None), clock
        )
        self.assertEqual(value, 0)

    def test_cache_hit_and_source_failures(self):
        self.use("Ollama", "OpenAI")

        def get(url, **kwargs):
            if "openai.com" in url:
                raise ReadError("proxy_denied", "代理拒绝连接 (403)")
            if kwargs.get("metadata"):
                return Document(b"", url, 304, {})
            return Document(
                b'[{"published_at":"2026-05-01T00:00:00Z","tag_name":"v1","html_url":"https://github.com/ollama/ollama/releases/tag/v1","reactions":{"total_count":0}}]',
                url,
                200,
                {"etag": "test"},
            )

        with patch("webread.Reader.get", side_effect=get):
            collector.collect()
            collector.collect()
            with d.engine.connect() as c:
                self.assertEqual(d.one(c, d.sources, name="Ollama")["status"], "未变化")
                self.assertEqual(d.one(c, d.sources, name="OpenAI")["status"], "失败")
                self.assertEqual(len(d.rows(c, d.raw)), 1)
                self.assertEqual(len(d.rows(c, d.source_checks)), 4)
                self.assertEqual(d.one(c, d.raw)["heat"], 0)
            with d.engine.begin() as c:
                d.add(c, d.keywords, kind="黑名单", word="Ollama")
            collector.collect()
        with d.engine.connect() as c:
            self.assertEqual(d.one(c, d.sources, name="Ollama")["status"], "无匹配")
            self.assertEqual(len(d.rows(c, d.raw)), 1)


class FollowUp(Isolated):
    def test_dated_release_and_written_links(self):
        def item(day, version):
            return [dict(identity="release:a:" + version, published=day, version=version)]

        refs = {
            1: item("2026-01-10", "demo==1.0"),
            2: item("2026-01-11", "demo==1.1"),
            3: item("2026-01-12", "demo==1.2"),
            4: item("2026-01-13", "other==1.2"),
            5: item("2026-01-12T12:00:00+08:00", "demo==1.3"),
            6: item(None, "demo==1.4"),
        }
        parents, series = scoring.families(refs, {k: dict(id=100 + k) for k in refs}, {101, 104})
        self.assertEqual(parents, {2: 1, 3: 2, 5: 2})
        self.assertEqual(series, {2: 101, 3: 101, 5: 101})

    def test_new_material_changes_angle_and_retains_original(self):
        self.use("Claude Code")
        now = datetime.now(d.TZ)

        def collect(items):
            entries = [
                (
                    f"Claude Code 发布 v{i}",
                    f"https://github.com/anthropics/claude-code/releases/tag/v{i}",
                    (now - timedelta(days=10 - i)).isoformat(),
                    text,
                    None,
                )
                for i, text in items
            ]
            with patch("collector.fetch", return_value=(entries, None)):
                collector.collect()
            editorial.analyze()

        collect([(1, "MCP support for querying the demonstration store inventory.")])
        with patch("editorial.get_bytes", return_value=b"<title>v1</title>"):
            aid = editorial.write(1, "微信")
        with d.engine.connect() as c:
            initial = d.one(c, d.articles, id=aid)
            self.assertEqual(d.one(c, d.cards, topic=1)["concept"], "MCP 工具发现")
        collect(
            [
                (2, "MCP clients now display a context window report for the test environment."),
                (3, "MCP clients for inventory checking in this demonstration."),
                (4, "Regular maintenance release with no documented technological details."),
            ]
        )
        with d.engine.connect() as c:
            choices = editorial.ranked(c)
            self.assertEqual(len(choices), 1)
            t = choices[0]
            self.assertEqual(d.one(c, d.cards, topic=t["id"])["concept"], "上下文窗口")
            self.assertEqual(d.one(c, d.events, id=t["event"])["analysis"]["previous_topic"], 1)
            self.assertEqual(initial, d.one(c, d.articles, id=aid))
            self.assertEqual(len(d.rows(c, d.versions)), 1)
            self.assertEqual(d.one(c, d.topics, id=1)["stage"], "已创作")
            self.assertEqual(len(d.rows(c, d.scores, d.scores.c.topic == 1)), 2)
