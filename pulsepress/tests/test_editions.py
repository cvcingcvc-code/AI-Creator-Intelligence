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

    def test_date_wrappers_and_all_registered_line_paths(self):
        fixture = (
            "- **[2025.03.02]** MoonOCR 正式发布，日期应当保留\n"
            "- **[2025.03]** MoonOCR 只到月份\n"
            "- [2025-03-01](docs/url) 发布了另一项\n"
            "- [2025-03-01 没有闭合的日期\n"
            "- 2025-03-01] 多了括号的日期\n"
            "- 2025-02-29 不存在的日期\n"
            "- 2025年03月01日： MoonOCR 翻译文档上线\n"
        )
        zh = editions.updates(fixture.encode())
        self.assertEqual([r.day for r in zh], ["2025-03-02", "2025-03-01"])
        for name, spec in BULLETINS.items():
            with self.subTest(name=name):
                items = list(editions.extract(spec, REV, fixture.encode(), b""))
                self.assertEqual(len(items), 2)
                urls = {article_url(item.url) for item in items}
                self.assertEqual(len(urls), 2)
                self.assertTrue(all(article_url(item.url) == item.url for item in items))
                for item in items:
                    self.assertTrue(editions.revision(dict(name=name, url=item.url)))
                    other = item.url.replace(spec.repository, "unregistered/repo")
                    self.assertNotIn("#L", article_url(other))

    def test_version_key_requires_named_project_and_complete_bilingual_release(self):
        heading = "- 2025-04-14 "
        left = "发布 RAGFlow 1.2.3。"
        right = "RAGFlow 1.2.3 released."

        def key(spec, zh=left, en=right):
            item = next(editions.extract(spec, REV, (heading + zh).encode(), (heading + en).encode()))
            return item.meta["series_id"]

        spec = BULLETINS["RAGFlow · 项目动态"]
        self.assertEqual(key(spec), "release:ragflow:1.2.3")
        self.assertTrue(key(SPEC).startswith("notice:"))
        for zh, en in [
            ("即将" + left, right),
            (left, "RAGFlow 1.2.3 not released."),
            (left, "RAGFlow 1.2.4 released."),
            (left, right + " Planned for testers."),
            (left, ""),
            (left + " 兼容插件", right),
        ]:
            self.assertTrue(key(spec, zh, en).startswith("notice:"), (zh, en))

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

    def test_project_field_is_not_a_term_or_a_vote(self):
        name = "AI-Trader · 项目动态"
        spec = BULLETINS[name]
        rows = list(
            editions.extract(
                spec, REV, "- 2025-09-02 修正测试环境的时区设置\n- 2025-09-01 增加时间校验设置".encode(), b""
            )
        )
        self.use(name)
        with patch("collector.fetch", return_value=(rows, None)):
            collector.collect()
            collector.collect()
        editorial.analyze()
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.raw)), 2)
            self.assertEqual(radar.matches(c, industry="AI 金融")["total"], 2)
            for refs in evidence.references(c).values():
                self.assertEqual(refs[0]["tags"][0], "AI 金融")
                self.assertNotIn("AI 金融", refs[0]["terms"])
                self.assertEqual(refs[0]["project_field"], "AI 金融")
                self.assertEqual(len(refs), 1)
                self.assertIsNone(refs[0]["heat"])
        broken = Entry(rows[0].title, rows[0].url.split("#")[0], None, rows[0].summary, meta=rows[0].meta)
        with patch("collector.fetch", return_value=([broken], None)), self.assertRaises(ValueError):
            collector.collect()
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.raw)), 2)
            self.assertEqual(d.one(c, d.sources, name=name)["status"], "失败")

    def test_notice_and_release_are_one_event_and_one_owner(self):
        name = "RAGFlow · 项目动态"
        spec = BULLETINS[name]
        self.use("RAGFlow", name)
        row = Entry(
            "RAGFlow 发布 v1.0.3",
            "https://github.com/infiniflow/ragflow/releases/tag/v1.0.3",
            "2025-02-09",
            "Fixture release",
            meta=dict(version="v1.0.3"),
        )

        def feed(src):
            if src["name"] == "RAGFlow":
                return [row], None
            return list(
                editions.extract(
                    spec,
                    REV,
                    "- 2025-02-09 发布 RAGFlow 1.0.3。".encode(),
                    b"- 2025-02-09 RAGFlow 1.0.3 released.",
                )
            ), None

        with patch("collector.fetch", side_effect=feed):
            collector.collect()
            collector.collect()
        editorial.analyze()
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.raw)), 2)
            self.assertEqual(len(d.rows(c, d.events)), 1)
            group = next(iter(evidence.references(c).values()))
            self.assertEqual(len(group), 2)
            self.assertEqual(evidence.coverage(group)["owners"], ["InfiniFlow"])
            self.assertEqual(group[0]["channel"], "项目发布")
            self.assertEqual(group[1]["match"], "identifier")
            pair = radar.matches(c, evidence="中英对照")["items"][0]
            self.assertEqual(pair["origin"], row.url)
            self.assertEqual(pair["summary"], row.summary)
            self.assertEqual(pair["notice"]["url"], group[1]["url"])
            self.assertEqual(pair["parallel"], group[1]["parallel"])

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
