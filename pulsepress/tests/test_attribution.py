"""Offline samples of subscription and origin attribution, including stale research."""

from unittest.mock import patch

from testing import Isolated

import collector
import db as d
import editorial
import evidence
import monitor
from catalog import CATALOG, ORIGINAL_FEEDS, SIBLING_FEEDS, destination, publisher_host
from channels import Entry

INDEX = "AI Search · 新闻索引"


class Attribution(Isolated):
    def fetch(self, name, rows):
        self.use(name)
        with patch("collector.fetch", return_value=(rows, None)):
            collector.collect(force=True)

    def test_sibling_channels_must_be_active_and_curated(self):
        catalog = {v.name: v for v in CATALOG.values()}
        for publisher, siblings in SIBLING_FEEDS.items():
            self.assertIn(publisher, ORIGINAL_FEEDS)
            self.assertTrue(all(catalog[publisher].owner == catalog[s].owner for s in siblings))
        self.fetch(
            "OpenAI Cookbook",
            [
                Entry(
                    "OpenAI example tutorial",
                    "https://github.com/openai/openai-cookbook/blob/main/example.md",
                    None,
                    "Example",
                )
            ],
        )
        with d.engine.begin() as c:
            all_sources = monitor.metadata(c)
            openai = next(v for v in all_sources if v["name"] == "OpenAI")
            companion = d.one(c, d.sources, name="OpenAI Cookbook")
            self.assertEqual(sum(v["initial"] for v in all_sources), 13)
            self.assertEqual(openai["companions"], [companion["id"]])
            self.assertEqual(monitor.overview(all_sources)["available"], 1)
            d.edit(c, d.sources, companion["id"], enabled=False)
            mimic = d.add(
                c,
                d.sources,
                name="OpenAI",
                url="https://example.org/openai",
                kind="custom",
                trust=7,
                enabled=True,
            )
            self.assertFalse(any(v["companions"] for v in monitor.metadata(c)))
            row = next(v for v in monitor.metadata(c) if v["id"] == mimic)
            self.assertFalse(row["initial"])
            self.assertFalse(monitor.leads(c, row))

    def test_host_labels_are_exact_and_cannot_elevate_indirect_evidence(self):
        self.assertFalse(destination("OpenAI", "https://openai.com.example.org/")["matches"])
        self.assertFalse(destination("机器之心", "https://mp.weixin.qq.com/s/story")["matches"])
        self.assertTrue(destination("Microsoft AI", "https://www.microsoft.com/en-us/research/")["matches"])
        spec = next(v for v in CATALOG.values() if v.name == "OpenAI")
        self.assertFalse(publisher_host(spec, "arxiv.org"))
        self.fetch("OpenAI", [Entry("A test paper", "https://arxiv.org/abs/2412.12345", None, "paper")])
        editorial.analyze()
        with d.engine.connect() as c:
            ref = evidence.references(c)[1][0]
            self.assertEqual(ref["channel"], "外链线索")
            self.assertFalse(ref["eligible"])
            self.assertFalse(ref["original"])
            self.assertEqual(evidence.coverage([ref])["owners"], [])

    def test_snapshot_uses_exact_observation_url_and_title(self):
        entry = Entry(
            "OpenAI demo story",
            "https://openai.com/index/test",
            None,
            "Article",
            meta={"listed_source": "OpenAI", "via": "https://example.org/test", "time_hint": "2026-01-01"},
        )
        self.fetch(INDEX, [entry])
        editorial.analyze()
        with d.engine.connect() as c:
            s = d.one(c, d.sources, name="OpenAI")
            result = monitor.leads(c, s)[0]
            self.assertIsNone(result["checked"])
            self.assertTrue(result["destination"]["matches"])
            self.assertEqual(result["reported"], "2026-01-01")
            self.assertFalse(evidence.references(c)[1][0]["original"])
        with patch("editorial.get_bytes", return_value=b"<title>OpenAI demo story</title>"):
            editorial.research(1)
        with d.engine.begin() as c:
            lead = monitor.leads(c, s)[0]
            self.assertTrue(lead["checked"])
            self.assertIn("仅核到题名", lead["result"])
            self.assertIn("仅有间接线索", d.one(c, d.notes, topic=1)["findings"]["独立核验"])
            d.edit(c, d.observations, lead["id"], title="Changed example")
            self.assertIn("标题已变化", monitor.leads(c, s)[0]["result"])

    def test_one_link_once_and_ten_limit(self):
        self.fetch(
            INDEX,
            [
                Entry(
                    f"Example AI report {i}",
                    f"https://openai.com/index/test-{i}",
                    None,
                    "Article",
                    meta={"listed_source": "OpenAI"},
                )
                for i in range(13)
            ],
        )
        self.fetch(
            "Agents Radar · 产品与机构",
            [
                Entry(
                    "Example AI report repeated",
                    "https://openai.com/index/test-12",
                    None,
                    "Article",
                    meta={"listed_source": "OpenAI"},
                )
            ],
        )
        with d.engine.connect() as c:
            s = next(x for x in monitor.metadata(c) if x["name"] == "OpenAI")
            self.assertEqual(s["leads"], 13)
            items = monitor.leads(c, s)
            self.assertEqual(len(items), 10)
            self.assertEqual(len({v["url"] for v in items}), 10)
            self.assertEqual(items[0]["title"], "Example AI report repeated")
