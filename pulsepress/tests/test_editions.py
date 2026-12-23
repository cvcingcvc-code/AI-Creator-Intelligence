"""Artificial notices test provenance and matching. No source or model network reads."""

from unittest import TestCase
from unittest.mock import Mock, patch

from testing import Isolated

import collector
import db as d
import editions
import editorial
import evidence
import radar
from catalog import BULLETINS, CATALOG
from channels import Entry
from webread import Document, ReadError, article_url
from writing.attribution import topic_label

NAME = "MiniCPM · 项目动态"
SPEC = BULLETINS[NAME]
SOURCE = CATALOG[SPEC.index]
REV = "b" * 40
ZH = """# 动态
- **2025-04-12** 我们正式发布 **ZetaJet 3.2**。支持智能问答。
- **2025-04-12** 新增 [CosmoX-1](./docs/zh/x.md) 图像编辑推理。
- **2025-02-30** 这条时间不存在
- 2999-12-31 这条时间属于未来
"""
EN = """- **April 12, 2025** CosmoX-1 is available for image editing.
- **April 12, 2025** Added support for ZetaJet 3.2, short demo.
"""


def entries(zh=ZH, en=EN, rev=REV):
    return list(editions.extract(SPEC, rev, zh.encode(), en.encode()))


def feed():
    return f"""<feed xmlns="http://www.w3.org/2005/Atom"><link href="{SPEC.index}"/>
    <entry><id>tag:github.com,2008:Grit::Commit/{REV}</id>
    <link href="https://github.com/{SPEC.repository}/commit/{REV}"/></entry></feed>""".encode()


class Notices(TestCase):
    def test_atom_validation(self):
        reader = Mock()
        raw = feed()
        for body in [
            b"",
            b"<!DOCTYPE test>" + raw,
            raw.replace(REV.encode(), b"../path"),
            raw.replace(b"/commit/", b"/different/"),
            raw.replace(SPEC.repository.encode(), b"other/project"),
        ]:
            with self.assertRaises(ReadError):
                editions.bulletins(SOURCE, Document(body, SPEC.index, 200, {}), reader)
        reader.get.assert_not_called()
        reader.get.side_effect = [Document(ZH.encode(), "", 200, {}), ReadError("not_found", "missing")]
        rows = list(editions.bulletins(SOURCE, Document(raw, SPEC.index, 200, {}), reader))
        self.assertEqual(len(rows), 2)
        self.assertTrue(all("parallel" not in v.meta for v in rows))
        for a in reader.get.call_args_list:
            self.assertTrue(
                a.args[0].startswith("https://raw.githubusercontent.com/" + SPEC.repository + "/" + REV + "/")
            )
            self.assertLessEqual(a.kwargs["limit"], 420000)

    def test_same_day_uses_subject_not_order(self):
        first, second = entries()
        self.assertIn("ZetaJet", first.meta["parallel"]["title"])
        self.assertNotIn("我们", first.title)
        self.assertTrue(first.meta["parallel"]["url"].endswith("?plain=1#L2"))
        self.assertTrue(second.meta["parallel"]["url"].endswith("?plain=1#L1"))
        self.assertEqual(article_url(first.url), first.url)
        self.assertFalse(article_url(first.url.replace(REV, "main")).endswith("#L2"))
        self.assertNotEqual(first.url, second.url)
        self.assertFalse(first.published)
        self.assertEqual(first.meta["time_hint"], "2025-04-12")
        self.assertNotIn("parallel", entries(en=EN.replace("12,", "13,"))[0].meta)
        self.assertNotIn("parallel", entries(en=EN + "- 2025-04-12 ZetaJet 3.2 released a plugin\n")[0].meta)
        self.assertNotIn("parallel", entries(zh=ZH + "- 2025-04-12 ZetaJet 3.2 修复\n")[0].meta)

    def test_extra_numbers_are_reviewable_not_equivalent(self):
        for change in ["ZetaJet 3.4", "ZetaJet 3.2 with 1200 features", "ZetaJet 3.2 is not available"]:
            row = entries(en=EN.replace("ZetaJet 3.2", change))[0]
            self.assertNotIn("parallel", row.meta)
            self.assertTrue(row.meta["parallel_warning"]["warning"])
        self.assertNotIn(
            "parallel",
            entries(
                "- 2025-01-01 我们新增支持了 GPU Training 教程\n",
                "- 2025-01-01 A different GPU Training guide\n",
            )[0].meta,
        )

    def test_invalid_origin_never_loads_unregistered_url(self):
        r = entries()[0]
        ref = dict(name=NAME, url=r.url, title=r.title, excerpt=r.summary, **r.meta)
        for url in (
            r.url.replace(REV, "main"),
            r.url.replace("OpenBMB", "test"),
            r.url + "?token=x",
            r.url.replace("README_zh.md", "SETUP.md"),
        ):
            read = Mock()
            self.assertFalse(editions.check(ref | dict(url=url), read)[1])
            read.assert_not_called()
        for title, en, expected in [
            (r.title, EN, True),
            ("wrong", EN, False),
            (r.title, EN.replace("3.2", "3.4"), False),
        ]:
            read = Mock(side_effect=[ZH.encode(), en.encode()])
            self.assertEqual(editions.check(ref | dict(title=title), read)[1], expected)
        self.assertIn("项目说明", topic_label(ref | dict(channel="机构声明")))


class Ingestion(Isolated):
    def collect(self, rows):
        self.use(NAME)
        with patch("collector.fetch", return_value=(rows, None)):
            collector.collect(force=True)
        editorial.analyze()

    def test_revisions_keep_original_permalinks(self):
        self.collect(entries())
        delta = entries("- 2025-05-06 新增 v3 SuperLib-R 训练教程\n" + ZH, EN, "d" * 40)
        self.collect(delta)
        self.collect(delta)
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.raw)), 3)
            self.assertEqual(len(d.rows(c, d.events)), 3)
            self.assertEqual(len(d.rows(c, d.observations)), 3)
            self.assertEqual(radar.matches(c, evidence="中英对照")["total"], 2)
            self.assertEqual(radar.matches(c, q="short demo")["total"], 1)
            result = evidence.references(c)
            self.assertEqual(len(result[1]), 1)
            self.assertEqual(result[1][0]["url"], entries()[0].url)
            self.assertEqual(evidence.coverage(result[1])["owners"], ["OpenBMB"])

    def test_conflict_marks_research_and_excludes_autowrite(self):
        en = EN.replace("3.2", "3.3")
        self.collect(entries(en=en))
        with patch("editorial.get_bytes", side_effect=[ZH.encode(), en.encode()]):
            editorial.research(1)
        with d.engine.connect() as c:
            self.assertEqual(radar.matches(c, evidence="双语待核")["total"], 1)
            a = d.one(c, d.events, id=1)["analysis"]
            self.assertFalse(a["suitable"])
            self.assertIn("中英文更新存在差别，需人工对照", a["reasons"])
            note = d.one(c, d.notes, topic=1)
            self.assertFalse(note["evidence"][0]["verified"])
            self.assertIn("3.3", note["findings"]["待核问题"])

    def test_directory_cannot_overwrite_chosen_excerpt(self):
        url = "https://openai.com/index/same-address"
        for source, summary in [
            ("OpenAI", "Author's own summary"),
            ("AI Search · 新闻索引", "Different directory wording"),
        ]:
            self.use(source)
            with patch(
                "collector.fetch", return_value=([Entry("Example release", url, d.now(), summary)], None)
            ):
                collector.collect(force=True)
        editorial.analyze()
        with d.engine.connect() as c:
            lead = radar.matches(c)["items"][0]
            self.assertEqual(lead["summary"], "Author's own summary")
            self.assertEqual(lead["source"], "OpenAI")
