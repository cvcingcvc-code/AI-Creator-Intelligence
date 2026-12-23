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

    def test_window_keeps_only_fully_closed_papers(self):
        spec = source("ACL · 2026 论文选读")
        xml = self.paper.replace("2026.tacl", "2026.acl").replace("10.8765/", "10.8765/v1/")
        half = (
            xml.split("</paper>")[0]
            + '</paper><paper id="3"><title>Ignore partial title</title><abstract>no end'
        )
        data = half.encode().ljust(spec.sample_bytes - 1, b" ") + b"\xe6"
        first = list(channels.parse(spec, Document(data, spec.url, 200, {}), Reader()))
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0].meta["doi"], "10.8765/v1/2026.a11")
        self.assertIn("192 KiB", first[0].meta["scope"])
        with self.assertRaises(ReadError):
            list(channels.parse(spec, doc(spec.url, half), Reader()))
        with self.assertRaises(ReadError):
            list(
                channels.parse(
                    spec, doc(spec.url, half.split("</paper>")[0].ljust(spec.sample_bytes)), Reader()
                )
            )
        body = (
            xml.split("<paper id=")[0]
            + "".join(f'<paper id="{i}"><title>sample {i}</title></paper>' for i in range(1, 65))
            + "</volume></collection>"
        )
        entries = list(channels.parse(spec, doc(spec.url, body), Reader()))
        self.assertEqual([v.title for v in entries], [f"sample {i}" for i in range(1, 13)])
        read = Mock(return_value=data)
        status, ok = evidence.acl_record(
            dict(name=spec.name, url=first[0].url, title=first[0].title, doi=first[0].meta["doi"]), read
        )
        self.assertTrue(ok, status)
        read.assert_called_once_with(spec.url, prefix=192 * 1024)

    def test_stream_stops_at_registered_prefix_and_keeps_other_limits(self):
        spec = source("ACL · 2026 论文选读")

        def chunks(_):
            for _ in range(3):
                yield b"a" * 65536
            raise AssertionError("unexpected full download")

        with patch("webread.httpx.stream") as stream:
            response = stream.return_value.__enter__.return_value
            response.status_code = 200
            response.headers = {}
            response.iter_bytes.side_effect = chunks
            reader = Reader()
            result = reader.get(spec.url, prefix=spec.sample_bytes)
            self.assertEqual(len(result.content), spec.sample_bytes)
            self.assertTrue(reader.attempts[-1]["sampled"])
            with self.assertRaises(ReadError):
                Reader().get(spec.url, limit=4096)
            with self.assertRaises(ValueError):
                Reader(True).get(spec.url, prefix=spec.sample_bytes)
            with self.assertRaises(ValueError):
                Reader().get(spec.url, limit=4096, prefix=spec.sample_bytes)

    def test_legacy_record_gains_doi_without_new_event_or_data_loss(self):
        name = "TACL · 2026"
        spec = source(name)
        self.use(name)
        xml = self.paper.replace("10.8765/", "10.8765/v1/")
        signed = doc(spec.url, xml)
        self.assertTrue(list(channels.parse(spec, signed, Reader())))
        without = doc(spec.url, xml.replace("<doi>10.8765/v1/2026.a11</doi>", ""))
        with patch("webread.Reader.get", return_value=without):
            collector.collect()
        with d.engine.begin() as c:
            self.assertEqual(d.one(c, d.features, item=1)["identity"], "")
            d.edit(
                c,
                d.source_checks,
                1,
                details={"cache": {"url": spec.url, "etag": "old"}, "policy": collector.digest("")},
            )
        with patch("webread.Reader.get", return_value=signed) as get:
            collector.collect()
        self.assertIsNone(get.call_args.kwargs["metadata"])
        editorial.analyze()
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.raw)), 1)
            self.assertEqual(len(d.rows(c, d.events)), 1)
            self.assertEqual(d.one(c, d.features, item=1)["identity"], "doi:10.8765/v1/2026.a11")
            self.assertEqual(radar.matches(c, "https://doi.org/10.8765/v1/2026.a11")["total"], 1)
        changed = doc(spec.url, xml.replace("10.8765/v1/2026.a11", "10.8765/v1/2026.other"))
        with patch("webread.Reader.get", return_value=changed):
            collector.collect()
        with d.engine.connect() as c:
            self.assertEqual(d.one(c, d.features, item=1)["identity"], "doi:10.8765/v1/2026.a11")
