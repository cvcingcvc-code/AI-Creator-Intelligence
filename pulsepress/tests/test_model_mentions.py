"""Synthetic fixtures for cross-project reading. No network."""

import unittest
from datetime import date
from unittest.mock import Mock, patch

from testing import Isolated

import collector
import db as d
import editorial
import evidence
import model_mentions as mm
import verification
from catalog import BULLETINS
from channels import Entry
from webread import ReadError

TODAY = date(2026, 12, 24)
MODEL = "Claude Sonnet 5.6"
NAME = "sonnet-5.6"
FIRST = "Change the CLI defaults for Claude Sonnet 5.6 when integrating."
SECOND = "Adapters team adds an example for Claude Sonnet 5.6 in the guide."


def example(name="Claude Code", uid=1, text=FIRST, day="2026-12-22"):
    spec = mm.SOURCES[name]
    return dict(
        id=uid,
        name=name,
        channel=spec.attribution,
        owner=spec.owner,
        kind=spec.kind,
        original=True,
        url=f"https://github.com/{spec.project}/releases/tag/v1.0",
        version="v1.0",
        excerpt=text,
        published=day,
    )


def page(ref, body=None):
    tag = ref["version"]
    repo = mm.SOURCES[ref["name"]].project
    text = ref["excerpt"] if body is None else body
    url = ref["url"]
    return (
        f"<title>Release {tag} · {repo}</title>"
        f'<meta property="og:url" content="{url}">'
        f'<div class="markdown-body" data-test-selector="body-content">{text}</div>'
    ).encode()


class ModelNames(unittest.TestCase):
    def test_names_and_variants(self):
        for left, right in [
            ("Qwen4-35B-A3B", "Qwen 4 35B A3B"),
            ("Claude Sonnet 5.6", "claude-sonnet-5-6"),
            ("DeepSeek-V4.1 Flash", "DeepSeek-V4.1-Flash"),
            ("MiniMax M3.1 Flash", "MiniMax-M3.1-Flash"),
            ("MiniCPM-V 4.7", "MiniCPM-V-4.7"),
            ("Kimi K3.1 Pro", "Kimi-K3.1-Pro"),
        ]:
            with self.subTest(left=left):
                names = set(mm.mentions(left))
                self.assertEqual(len(names), 1)
                self.assertEqual(names, set(mm.mentions("新版本" + right + "发布")))
        self.assertIn(NAME, mm.mentions("Anthropic: Opus 5.6, Sonnet 5.6."))
        self.assertNotIn(NAME, mm.mentions("Anthropic" + (" example" * 15) + " Sonnet 5.6"))
        for invalid in (
            "Sonnet 5.6",
            "custom-Claude-Sonnet-5-6",
            "Claude Code 5.6",
            "Qwen4",
            "my.qwen4-35B-A3B",
            "Qwen4-35B-A3B-FP8",
            "Qwen4 35B A3B int8",
            "DeepSeek-V4.1 Flash-1017",
            "DeepSeek-V4.1-Flash-1017",
            "Kimi K3.1 Pro preview",
            "GLM-5.6 Air-x",
            "GPT-4.5-mini_preview",
        ):
            self.assertFalse(mm.mentions(invalid), invalid)
        for a, b in (
            ("Kimi K3.1 Pro", "Kimi K3"),
            ("Qwen4 35B", "Qwen4 35B A3B"),
            ("GPT-5.1", "GPT-5.1 Pro"),
            ("GLM 4.6 Air", "GLM-4.6"),
        ):
            self.assertTrue(set(mm.mentions(a)).isdisjoint(mm.mentions(b)))

    def test_only_the_canonical_release_body(self):
        ref = example()
        for mask in (
            "<nav>{}</nav>",
            "<script>{}</script>",
            '<b aria-hidden="true">{}</b>',
            "<em hidden>{}</em>",
            '<div class="d-none">{}</div>',
            '<span style="display: none">{}</span>',
            '<a href="{}">read</a>',
            "<svg><title>{}</title></svg>",
            "<table><tr><td>Claude Sonnet</td><td>5.6</td></tr></table>",
        ):
            data = page(ref, "sample" + mask.format(MODEL)) + f"<p>{MODEL}</p>".encode()
            ok, valid, text = mm.read_project(ref, Mock(return_value=data), evidence.check_page)
            self.assertTrue(valid, ok)
            self.assertFalse(mm.mentions(text), mask)
        for bad in (
            page(ref)[:-6],
            page(ref).replace(b"body-content", b"footer-content"),
            page(ref).replace(b"v1.0", b"v1.01"),
        ):
            self.assertFalse(mm.read_project(ref, Mock(return_value=bad), evidence.check_page)[2])
        self.assertIn(
            NAME, mm.mentions(mm.ReleaseBody().excerpt_text(page(ref, "<p>Claude <b>Sonnet</b> 5.6</p>")))
        )

    def test_registration_and_dates(self):
        a = example()
        b = example("LangChain", 2, SECOND)
        self.assertIn(2, mm.peers({1: [a], 2: [b]}, TODAY))
        for fields in (
            dict(name="user"),
            dict(channel="用户订阅"),
            dict(owner="copy"),
            dict(original=False),
            dict(kind="rss"),
            dict(match="syndication"),
            dict(prerelease=True),
            dict(published=None),
            dict(published="2026-12-26"),
            dict(published="2026-10-20"),
            dict(published="invalid"),
            dict(url=b["url"] + "?x=y"),
            dict(url=b["url"].replace("github.com", "example.org")),
            dict(url=b["url"] + "/../v1.0", version="v1.0/../v1.0"),
            dict(version="v1.0rc3", url=b["url"] + "rc3"),
            dict(citations=[a["url"]]),
            dict(parallel_warning="conflict"),
            dict(via=a["url"]),
            dict(excerpt=a["excerpt"]),
            dict(excerpt=a["excerpt"].replace("Change", "Set")),
            dict(excerpt="Sample mentioning Claude Sonnet 5.5."),
        ):
            self.assertFalse(mm.peers({1: [a], 2: [b | fields]}, TODAY), fields)
        self.assertFalse(mm.separate(a, b | dict(owner=a["owner"])))
        update = b | dict(published=None, time_hint=b["published"], time_label="条目更新时间")
        self.assertEqual(mm.source_date(update), date(2026, 12, 22))
        self.assertFalse(mm.source_date(update | dict(time_label="采集时间")))

    def test_revision_locked_bulletin(self):
        name = next(iter(BULLETINS))
        spec = BULLETINS[name]
        rev = "e" * 40
        a = example(name) | dict(
            version=None,
            time_hint="2026-12-22",
            url=f"https://github.com/{spec.repository}/blob/{rev}/{spec.chinese}?plain=1#L23",
        )
        self.assertEqual(mm.source_date(a), date(2026, 12, 22))
        for url in (a["url"].replace(rev, "main"), a["url"].split("#")[0], a["url"] + "x"):
            self.assertIsNone(mm.source_date(a | dict(url=url)))

    def test_stop_requests_and_no_false_positive(self):
        first = example()
        second = example("LangChain", 2, SECOND)
        third = example("vLLM", 3, "Another work in progress using " + MODEL)
        read = Mock(side_effect=ReadError("rate_limit", "HTTP 429"))
        for body in ("", "Claude Sonnet 5.1"):
            result = mm.compare(first, body, [second, third], read, evidence.check_page, TODAY)
            self.assertEqual(len(result), 2)
            self.assertIn("未发起", result[0]["reason"])
            self.assertFalse(any(x["matched"] for x in result))
        read.assert_not_called()
        result = mm.compare(first, FIRST, [second, third], read, evidence.check_page, TODAY)
        read.assert_called_once_with(second["url"])
        self.assertIn("429", result[0]["reason"])
        self.assertIn("暂缓", result[1]["reason"])
        self.assertFalse(any(x["matched"] for x in result))
        for data in (page(second, "另一个型号"), page(first), page(second, "")):
            row = mm.compare(first, FIRST, [second], Mock(return_value=data), evidence.check_page, TODAY)[0]
            self.assertFalse(row["matched"])
            self.assertFalse(row["other"]["term"])

    def test_two_targets_and_excerpt_limit(self):
        a = example()
        others = [
            example(name, i + 2, SECOND + name) for i, name in enumerate(("LangChain", "Ollama", "vLLM"))
        ]
        pages = {b["url"]: page(b, "padding " * 400 + SECOND + " end" * 800) for b in others}
        read = Mock(side_effect=pages.get)
        results = mm.compare(a, FIRST, others, read, evidence.check_page, TODAY)
        self.assertEqual(len(results), 2)
        self.assertEqual(read.call_count, 2)
        for row in results:
            self.assertTrue(row["matched"])
            self.assertLess(len(row["other"]["excerpt"]), 205)
            self.assertEqual(row["key"], NAME)
            self.assertIn(MODEL, row["other"]["excerpt"])


class ProjectNotes(Isolated):
    def test_evidence_never_promoted_or_scored(self):
        refs = [example(), example("LangChain", 2, SECOND)]
        self.use(*(r["name"] for r in refs))

        def feed(source):
            ref = next(r for r in refs if r["name"] == source["name"])
            return [
                Entry(ref["name"] + " v1.0", ref["url"], d.now(), ref["excerpt"], meta={"version": "v1.0"})
            ], None

        with patch("collector.fetch", side_effect=feed):
            collector.collect()
        with patch("scoring.model_mentions.peers", return_value={}):
            editorial.analyze()
        with d.engine.connect() as c:
            before = d.rows(c, d.scores)
        editorial.analyze()
        with d.engine.connect() as c:
            self.assertEqual(before, d.rows(c, d.scores))
            events = d.rows(c, d.events)
            self.assertEqual(len(events), 2)
            for event in events:
                info = event["analysis"]
                self.assertEqual(len(info["model_peers"]), 1)
                self.assertEqual(len(info["coverage"]["owners"]), 1)
                self.assertFalse(info["coverage"]["candidates"])
                old = info["model_peers"][0]
                self.assertEqual(
                    evidence.other_projects(c, dict(model_peers=[old | dict(reference=1000)])), []
                )
            tid = d.rows(c, d.topics)[0]["id"]
        pages = {r["url"]: page(r) for r in refs}
        with (
            patch("editorial.get_bytes", side_effect=pages.get) as read,
            patch("evidence.package", return_value=None),
            patch("evidence.distributors.records", return_value=[]),
        ):
            editorial.research(tid)
            self.assertEqual(read.call_count, 2)
        with d.engine.connect() as c:
            note = d.one(c, d.notes, topic=tid)
            self.assertEqual(note["status"], "待人工核验")
            self.assertEqual(len(note["evidence"]), 1)
            self.assertIn("独立证据不足", note["findings"]["独立核验"])
            self.assertTrue(verification.references(note)["comparisons"][0]["matched"])
            self.assertEqual(verification.references({})["comparisons"], [])
