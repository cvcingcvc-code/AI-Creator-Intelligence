"""Short synthetic files only. No network and no subscriber data."""

import json
from unittest.mock import Mock, patch

from testing import Isolated

import bulletins as b
import channels
import collector
import db as d
import editorial
import evidence
import radar
from catalog import CATALOG, JOURNALS
from webread import Document, Reader, ReadError


def source(name):
    return next(s for s in CATALOG.values() if s.name == name)


def doc(url, text):
    return Document(text.encode(), url, 200, {})


class Bulletins(Isolated):
    paper = """<collection id="2026.tacl"><volume id="1" type="journal" ingest-date="2026-01-03">
    <paper id="2" ingest-date="2026-03-04"><title>Improving <i>data</i> extraction</title>
      <author><first>纪</first><last>某某</last><affiliation>Ignore</affiliation></author>
      <author><first>Alex</first><last>Tester</last></author>
      <abstract>Sample metadata about language model evaluation</abstract>
      <doi>10.8765/2026.a11</doi></paper></volume></collection>"""
    markdown = """---
title: "Making AI tools reliable"
date: 2025-11-12
description: >-
  Make the first tool use
  easier to inspect.
author: 'Example Team'
---
Use [paper](https://arxiv.org/pdf/2510.12345.pdf),
[ignored](https://example.com/unrelated), [hidden](https://github.com/dir?private=1)
"""
    name = "2025-11-12-demo.mdx"

    def test_dated_markdown_scalar_selection_and_fixed_origin(self):
        spec = source("Cloudflare · Agents SDK")
        site = JOURNALS[spec.name]
        item = {
            "type": "file",
            "size": 120,
            "name": self.name,
            "path": site.directory + "/" + self.name,
            "download_url": "https://example.com/do-not-use",
        }
        payload = [
            item,
            item,
            item | {"path": "other/dir"},
            item | {"type": "symlink"},
            item | {"size": 500000},
        ]
        for bad in (
            "2025-11-12-../../file.md",
            "2025-02-30-test.md",
            "2025-11-12-photo.jpg",
            "2025-11-12-a.md?x",
            "2099-11-12-pending.md",
            None,
        ):
            payload.append(item | {"name": bad, "path": site.directory + "/" + str(bad)})
        index = doc(spec.url, json.dumps(payload))
        target = site.raw + self.name
        reader = Mock(spec=Reader)
        reader.get.return_value = doc(target, self.markdown)
        entries = list(channels.parse(spec, index, reader))
        self.assertEqual(len(entries), 1)
        reader.get.assert_called_once_with(target, limit=480000)
        e = entries[0]
        self.assertEqual(e.url, site.browse + self.name)
        self.assertEqual(e.meta["byline"], "Example Team")
        self.assertEqual(e.summary, "Make the first tool use easier to inspect.")
        self.assertEqual(e.meta["citations"], ["https://arxiv.org/abs/2510.12345"])
        self.assertEqual(e.published, "2025-11-12")
        ref = dict(name=spec.name, url=e.url, title=e.title, published=e.published, excerpt=e.summary)
        read = Mock(return_value=self.markdown.encode())
        self.assertTrue(b.check(ref, read)[1])
        read.assert_called_once_with(target)
        self.assertFalse(b.check(ref | {"url": site.browse + "../" + self.name}, read)[1])
        read.assert_called_once()
        self.assertFalse(b.check(ref | {"title": "changed"}, read)[1])
        self.assertFalse(b.check(ref | {"published": "2025-11-10"}, read)[1])
        self.assertFalse(b.check(ref | {"excerpt": "another text"}, read)[1])

    def test_aggregator_and_file_name_dates_never_verify_underlying_occurrence(self):
        name = "Smol.AI 日报"
        site = JOURNALS[name]
        file = "25-11-12-title.md"
        data = self.markdown.replace("2025-11-12", "2025-11-12T23:00:00.000Z").encode()
        row = b.post(site, file, data)
        self.assertIsNone(row.published)
        self.assertEqual(row.meta["time_label"], "日报收录日期")
        ref = dict(name=name, title=row.title, url=row.url, time_hint="2025-11-13T07:00:00+08:00")
        status, verified = b.check(ref, lambda _: data)
        self.assertIn("原始报道仍需查证", status)
        self.assertFalse(verified)
        row = b.post(
            JOURNALS["vLLM 技术博客"], self.name, self.markdown.replace("date: 2025-11-12\n", "").encode()
        )
        self.assertIsNone(row.published)
        self.assertEqual(row.meta["time_label"], "文件标注日期")
        for key in ("hidden: true", "draft: yes", "published: false", "date: 2025-13-32", "date: 2099-12-01"):
            self.assertIsNone(b.post(site, file, self.markdown.replace("date: 2025-11-12", key).encode()))
        self.assertIsNone(b.post(site, file, b"bad markdown without front matter"))

    def test_journal_number_title_doi_and_authors(self):
        spec = source("TACL · 2026")
        self.use(spec.name)
        with patch("webread.Reader.get", return_value=doc(spec.url, self.paper)):
            collector.collect()
        editorial.analyze()
        with d.engine.connect() as c:
            ref = evidence.references(c, 1)[1][0]
            self.assertEqual(ref["channel"], "期刊论文")
            self.assertIsNone(ref["published"])
            self.assertEqual(ref["time_hint"], "2026-03-04")
            self.assertEqual(ref["title"], "Improving data extraction")
            self.assertEqual(ref["byline"], "纪 某某、Alex Tester")
            self.assertTrue(ref["original"])
            for q in ("10.8765/2026.a11", "Alex Tester", "某某"):
                self.assertEqual(radar.matches(c, q)["total"], 1, q)
        read = Mock(return_value=self.paper.encode())
        status, checked = evidence.check_page(ref, read)
        self.assertTrue(checked)
        self.assertIn("DOI、署名一致（同源）", status)
        read.assert_called_once_with(spec.url)
        self.assertFalse(evidence.check_page(ref | {"url": "https://example.org/wrong"}, read)[1])
        read.assert_called_once()
        for field in ("title", "byline", "doi"):
            self.assertFalse(evidence.check_page(ref | {field: "changed"}, read)[1])
        for body in ("<!DOCTYPE foo>", "<!ENTITY secret>", self.paper.replace("2026.tacl", "2026.cl")):
            with self.assertRaises(ReadError):
                list(channels.parse(spec, doc(spec.url, body), Reader()))

    def test_official_atom_route_preserves_project_identity(self):
        spec = source("Claude Code")
        url = spec.alternatives[0]
        xml = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>v1</title><link href="https://github.com/anthropics/claude-code/releases/tag/v1"/><updated>2025-11-01T00:00:00Z</updated></entry></feed>'
        row = {"url": spec.url, "name": spec.name}
        with patch(
            "webread.Reader.get", side_effect=[ReadError("not_found", "HTTP 404"), doc(url, xml)]
        ) as read:
            entries, error = collector.fetch(row)
        self.assertIsNone(error)
        self.assertEqual(read.call_args.args[0], url)
        self.assertEqual(entries[0].meta["version"], "v1")
        self.assertIsNone(entries[0].published)
        self.assertTrue(row["_report"]["fallback"])
