"""Fixed, synthetic local prompts. No actual model service or publisher used here."""

import os
from unittest.mock import patch

from fastapi.testclient import TestClient
from testing import Isolated

import db as d
from main import app
from writing import exercise, locator, production


def result(text):
    return {"choices": [{"message": {"content": text}}], "usage": {"total_tokens": 78}}


class Exercise(Isolated):
    def setUp(self):
        super().setUp()
        self.enterContext(
            patch.dict(
                os.environ,
                PULSE_ENABLE_LOCAL="1",
                **{
                    role + "_" + key: value
                    for role in ("TEXT", "REVIEW")
                    for key, value in dict(
                        PROVIDER="local", MODEL="qwen3-0.6b", BASE_URL="http://127.0.0.1:12345/v1"
                    ).items()
                },
            )
        )
        self.client = TestClient(app, headers={"X-Pulse": "1"})
        with d.engine.begin() as c:
            d.put(c, d.settings, dict(name="config"), value=dict(tokens=50000, prompt="私人写作偏好"))

    def run_case(self, role, index, **extra):
        return self.client.post(
            f"/api/models/{role}/exercise", json=dict(slot="primary", model="qwen3-0.6b", index=index) | extra
        )

    def test_positions_and_no_claim(self):
        with patch(
            "models._send", side_effect=[result(x) for x in ["P1", "P1", "P6 " + exercise.CLAIM, "无。"]]
        ) as send:
            cases = [self.run_case("REVIEW", i).json() for i in range(4)]
            self.assertEqual([c["match"] for c in cases], [True, False, True, True])
            self.assertTrue(all(r["trace"]["cost"] == 0 for r in cases))
            self.assertEqual(send.call_count, 4)
            for i, req in enumerate(send.call_args_list):
                text = req.args[2]["messages"][1]["content"]
                self.assertNotIn("私人写作偏好", str(req))
                self.assertEqual(text.count(exercise.CLAIM), int(i < 3))
                if i < 3:
                    self.assertIn(cases[i]["expected"] + " " + exercise.CLAIM, text)
        with d.engine.connect() as c:
            self.assertEqual(len(d.rows(c, d.usage)), 4)
            self.assertFalse(d.rows(c, d.articles) or d.rows(c, d.raw) or d.rows(c, d.review_runs))

    def test_wrong_model_scope_and_over_budget(self):
        with patch("models._send") as send:
            self.assertEqual(self.run_case("TEXT", 2).status_code, 400)
            self.assertEqual(self.run_case("REVIEW", 0, model="changed").status_code, 400)
            self.assertEqual(self.run_case("REVIEW", 0, query="不可自定义").status_code, 422)
            self.assertEqual(self.run_case("REVIEW", False).status_code, 422)
            self.assertEqual(self.run_case("IMAGE", 0).status_code, 422)
            with patch.dict(
                os.environ,
                TEXT_PROVIDER="openai",
                TEXT_USD_PER_MILLION="2",
                TEXT_BASE_URL="",
                PULSE_ENABLE_PAID="1",
                TEXT_API_KEY="temporary",
            ):
                self.assertEqual(self.run_case("TEXT", 0).status_code, 400)
            with d.engine.begin() as c:
                d.put(c, d.settings, dict(name="config"), value=dict(tokens=30))
            blocked = self.run_case("TEXT", 0).json()
            self.assertFalse(blocked["match"])
            self.assertEqual(blocked["trace"]["state"], "未请求")
            send.assert_not_called()

    def test_raw_replies_and_private_settings_never_reappear(self):
        marker = "私有回复内容不该进入网页"
        with patch("models._send", side_effect=[result(exercise.OPENINGS[0][1]), result(marker)]) as send:
            first = self.run_case("TEXT", 0).json()
            self.assertEqual(first["observed"], "没有可用的新内容")
            second = self.run_case("TEXT", 1)
            self.assertFalse(second.json()["match"])
            self.assertNotIn(marker, second.text)
            self.assertNotIn("私人写作偏好", str(send.call_args_list))
            self.assertNotIn(marker, self.client.get("/api/models").text)

    def test_local_subset_retains_labels_and_never_invents_text(self):
        sections = {f"P{i}": f"2026 年 3 月 {i} 日。" for i in range(1, 9)}
        sections["P9"] = "没有数字的导语"
        sections["P10"] = "开场白" * 80 + exercise.CLAIM + "结束" * 150
        candidates = locator.candidates(sections)
        self.assertEqual(list(candidates), ["P1", "P2", "P3", "P4", "P10"])
        self.assertIn(exercise.CLAIM, candidates["P10"])
        self.assertTrue(all(len(v) <= 150 and v in sections[k] for k, v in candidates.items()))
        self.assertNotIn("P5", locator.locate(candidates, "P5"))

    def test_single_locator_refuses_unmatched_quotes(self):
        sections = {"P1": "短导语", "P2": exercise.CLAIM}
        self.assertEqual(locator.locate(sections, "P2：" + exercise.CLAIM), "P2")
        self.assertEqual(locator.locate(sections, "P1：" + exercise.CLAIM), "")
        for rejected in (
            "P11",
            "P2 无",
            "P2 无依据",
            "P1\nP2",
            "资料 P2",
            "P2 https://example.org",
            "已核验通过",
        ):
            self.assertFalse(locator.question(sections, rejected))
        self.assertEqual(locator.locate(sections, "无。"), "无")
        note = {"evidence": [dict(name="测试", title="测试材料")]}
        article = dict(id=42, rev=1, title="练习", body=exercise.CLAIM)
        with patch("models._send", side_effect=[result("P2"), result("无"), result("P1 " + exercise.CLAIM)]):
            a, b, c = [production.review_text(article, note, automatic=False) for _ in range(3)]
            self.assertIn(exercise.CLAIM, a[0])
            self.assertEqual(a[1]["scope"], "单段数据核对")
            self.assertEqual(a[1]["selected"], ["资料"])
            self.assertFalse(b[0])
            self.assertIn("仍需人工核对", b[1]["discarded"])
            self.assertFalse(c[0])
