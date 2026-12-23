"""No network or real performance in these examples. No publishing capability used."""

from unittest.mock import patch

from fastapi.testclient import TestClient
from testing import Isolated, sample_draft

import db as d
import editorial as ed
import verification
from main import app


class FactChecks(Isolated):
    def setUp(self):
        super().setUp()
        self.aid = sample_draft(self)
        self.client = TestClient(app, headers={"X-Pulse": "1"})

    def current(self):
        response = self.client.get("/api/article/1")
        self.assertEqual(response.status_code, 200, response.text[:150])
        return response.json()

    def mark(self, key="source", rev=1, outcome="已核对", reason="核对时间和适用条件", last=0, link=""):
        return self.client.post(
            "/api/article/1/facts",
            json=dict(key=key, rev=rev, outcome=outcome, reason=reason, last=last, link=link),
        )

    def action(self, action, rev=1, text=""):
        return self.client.post("/api/decision/1", json=dict(action=action, rev=rev, text=text))

    def edit(self, **data):
        with d.engine.begin() as c:
            return ed.save(c, self.aid, **data)

    def test_objection_blocks_and_never_auto_confirms(self):
        initial = self.current()
        self.assertEqual(initial["facts"]["pending"], 0, initial["facts"])
        self.assertIn("独立", initial["facts"]["source"]["status"])
        with patch("models._send") as paid:
            self.assertEqual(self.mark(outcome="存疑", reason="无法查到该条记录").status_code, 200)
            current = self.current()
            self.assertEqual(current["facts"]["pending"], 1)
            self.assertEqual(self.action("核验").status_code, 400)
            self.assertEqual(self.action("通过").status_code, 400)
            self.assertEqual(self.mark().status_code, 400)
            last = current["facts"]["items"][0]["decision"]["id"]
            self.assertEqual(
                self.mark(last=last, link=initial["note"]["evidence"][0]["url"]).status_code, 200
            )
            self.assertEqual(self.current()["article"]["fact_check"], "待核验")
            self.assertEqual(self.action("通过").status_code, 400)
            self.assertEqual(self.action("核验").status_code, 200)
            self.assertEqual(self.action("通过").status_code, 200)
            self.assertEqual(self.mark(last=last).status_code, 409)
            self.assertEqual(self.action("退回", text="需修改标题").status_code, 200)
            self.assertEqual(self.current()["article"]["fact_check"], "待核验")
            self.assertEqual(self.action("通过").status_code, 400)
            paid.assert_not_called()
        history = self.current()["facts"]["history"]
        self.assertEqual([r["outcome"] for r in history], ["退回", "已核验", "已核对", "存疑"])
        self.assertEqual(history[1]["extra"]["decisions"], [history[2]["id"]])
        self.assertEqual(self.client.get("/api/state").json()["distribution_jobs"], [])

    def test_modified_fact_and_new_claims_are_checked_even_if_visual(self):
        data = self.current()
        raw = data["article"]["body"]
        body = (
            raw.replace(data["generation"]["context"]["fact"], "")
            + "\n我亲测效率提升了 88%。\n假设花费 777 元。"
        )
        self.edit(body=body, title="业内首个演示", intro="读者增长99%", comment="我花了两周。")
        current = self.current()
        flagged = [it for it in current["facts"]["items"] if it["pending"]]
        self.assertEqual(len(flagged), 6, flagged)
        self.assertIn("新增数字", str(flagged))
        self.assertEqual(flagged[0]["key"], "source")
        self.assertEqual(self.action("核验", 2).status_code, 400)
        self.assertEqual(self.mark(rev=1).status_code, 409)
        self.edit(**{k: data["article"][k] for k in ("body", "title", "intro", "comment")})
        self.assertEqual(self.current()["facts"]["pending"], 0)
        with d.engine.begin() as c:
            d.edit(c, d.assets, data["assets"][0]["id"], heading="效率提升 80%")
            ed.save(c, 1)
        self.assertEqual(self.action("核验", 4).status_code, 400)
        self.assertIn("配图 1", str(self.current()["facts"]["items"]))

    def test_facts_are_separate_from_export_and_versioned(self):
        note = "只在私有核对记录里出现"
        self.assertEqual(self.mark(reason=note).status_code, 200)
        self.assertEqual(self.action("核验").status_code, 200)
        self.assertNotIn(note, self.current()["html"])
        self.assertNotIn(note, self.client.get("/api/export/1/html").text)
        self.edit(title="另一个标题")
        current = self.current()
        self.assertIsNone(current["facts"]["items"][0]["decision"])
        self.assertIsNone(current["facts"]["signoff"])
        self.assertIn(note, str(current["facts"]["history"]))
        self.assertEqual(self.action("通过", rev=2).status_code, 400)
        self.assertEqual(self.mark(key="unknown", rev=2).status_code, 400)

    def test_public_links_and_input_validation(self):
        for url in [
            "javascript:alert(0)",
            "https://reader@example.org",
            "https://127.0.0.1/",
            "https://x.example.org/blog?access_token=sample",
            "https://test.local/page",
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.mark(link=url).status_code, 400)
        self.assertEqual(self.mark(reason="    ").status_code, 400)
        self.assertFalse(self.current()["facts"]["history"])
        self.assertEqual(
            verification.link_only("https://example.org/origin?utm_source=test"), "https://example.org/origin"
        )

    def test_excessive_risks_require_editing(self):
        a = self.current()["article"]
        self.edit(body=a["body"] + "\n" + "据统计成本下降50%。" * 40)
        facts = self.current()["facts"]
        self.assertEqual(facts["items"][-1]["key"], "overflow")
        self.assertEqual(self.mark("overflow", 2).status_code, 400)
        self.assertEqual(self.action("核验", 2).status_code, 400)

    def test_objections_survive_an_unrelated_edit_but_not_later_resolution(self):
        self.assertEqual(self.mark(outcome="存疑", reason="需核对原始日期").status_code, 200)
        self.edit(title="只修改标题")
        self.assertEqual(self.action("核验", 2).status_code, 400)
        item = self.current()["facts"]["items"][0]
        self.assertEqual(item["objection"]["reason"], "需核对原始日期")
        self.assertIsNone(item["decision"])
        self.assertEqual(self.mark(rev=2).status_code, 200)
        self.assertEqual(self.action("核验", 2).status_code, 200)
        self.edit(title="再次修改标题")
        self.assertEqual(self.current()["facts"]["pending"], 0)
        self.assertIsNone(self.current()["facts"]["signoff"])

    def test_stale_confirmation_with_new_objection(self):
        self.assertEqual(self.action("核验").status_code, 200)
        self.assertEqual(self.mark(key="lesson", outcome="存疑").status_code, 200)
        self.assertEqual(self.action("通过").status_code, 400)
        self.assertEqual(self.current()["article"]["fact_check"], "待核验")

    def test_sales_claims_never_depend_on_model_locators(self):
        for claim in (
            "项目已经售出了 10000 个授权。",
            "销售额超过两万元。",
            "下载量突破了一百万。",
            "月活达到１００万。",
            "该产品测试成功率超过了百分之九十五。",
        ):
            self.assertIn("数值或效果", verification.risk_phrases(claim))
        self.assertFalse(verification.risk_phrases("这次更新修正了导入表格时的一个错误。"))
        a = self.current()["article"]
        for n, position in enumerate((0, 3, 5), 2):
            lines = a["body"].splitlines()
            lines.insert(position, "项目已经售出了 10000 个授权。")
            self.edit(body="\n".join(lines))
            self.assertEqual(self.current()["facts"]["pending"], 1)
            self.assertEqual(self.action("核验", n).status_code, 400)
