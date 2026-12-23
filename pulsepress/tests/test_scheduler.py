"""Use a controlled Beijing clock to test missed slots and queue transactions."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from testing import Isolated

import db as d
import jobs


def at(time, day=20):
    return datetime.fromisoformat(f"2026-01-{day}T" + time).replace(tzinfo=d.TZ)


class Scheduling(Isolated):
    def runs(self):
        with d.engine.connect() as c:
            return d.rows(c, d.runs, order=d.runs.c.id)

    def config(self, clock="01:01", **kw):
        with d.engine.begin() as c:
            old = d.config(c)
            updated = old | kw
            jobs.reset_schedule(c, old, updated, at(clock))
            d.put(c, d.settings, dict(name="config"), value=updated)

    def marker(self):
        with d.engine.connect() as c:
            return jobs.cursor(c)

    def test_boot_and_repeated_checks(self):
        jobs.tick(at("08:44"))
        self.assertFalse(self.runs())
        jobs.tick(at("10:00").astimezone(timezone.utc))
        with ThreadPoolExecutor(max_workers=6) as pool:
            list(pool.map(jobs.tick, [at("10:00")] * 12))
        self.assertEqual([r["kind"] for r in self.runs()], ["全网检索"])
        self.assertTrue(self.runs()[0]["slot"].endswith("T10:00:00+08:00"))
        self.assertFalse(self.marker().get("recovery"))
        jobs.tick(at("09:59"))
        jobs.tick(at("10:00"))
        self.assertEqual(len(self.runs()), 1)

    def test_morning_backfill_orders_dependencies(self):
        jobs.tick(at("04:20"))
        jobs.tick(at("08:45"))
        records = self.runs()
        self.assertEqual([r["kind"] for r in records], ["全网检索", "研究", "创作", "图文审核", "整理"])
        self.assertEqual([r["slot"][-14:-9] for r in records], ["08:00", "07:00", "07:30", "08:00", "08:30"])
        self.assertEqual(self.marker()["recovery"]["combined"], 2)
        self.assertTrue(all("当日补跑" in r["log"][0] for r in records))
        jobs.tick(at("08:46"))
        self.assertEqual(self.runs(), records)
        self.assertEqual(self.marker()["recovery"]["jobs"][0]["id"], records[0]["id"])

    def test_restart_crossing_midnight(self):
        jobs.tick(at("05:40", 18))
        jobs.tick(at("03:20"))
        self.assertEqual([r["kind"] for r in self.runs()], ["全网检索", "备份"])
        self.assertTrue(all("2026-01-20" in r["slot"] for r in self.runs()))
        self.assertNotIn("复盘", [r["kind"] for r in self.runs()])

    def test_no_replay_when_disabled_or_manual(self):
        self.config(catch_up=False)
        jobs.tick(at("01:30"))
        jobs.tick(at("11:10"))
        self.assertFalse(self.runs())
        jobs.tick(at("12:00"))
        self.assertEqual(len(self.runs()), 1)
        self.config(mode="手动", catch_up=True)
        jobs.tick(at("14:00"))
        self.assertEqual(len(self.runs()), 1)
        self.assertEqual(self.runs()[0]["status"], "已取消")

    def test_pause_preserves_manual_requests_and_resets_cursor(self):
        jobs.tick(at("04:20"))
        manual = jobs.enqueue("指定研究", dict(topic=1))
        jobs.tick(at("06:30"))
        self.config(paused=True, clock="06:40")
        jobs.tick(at("07:00"))
        self.config(paused=False, clock="08:41")
        jobs.tick(at("08:45"))
        self.assertFalse([r for r in self.runs() if r["slot"] and not r["cancel"]])
        self.assertEqual(next(r for r in self.runs() if r["id"] == manual)["status"], "排队中")
        self.assertEqual(len(self.runs()), 2)

    def test_atomic_rollback_and_retry(self):
        jobs.tick(at("06:53"))
        initial = self.marker()
        original = jobs.add_run

        def exception(c, k, **kw):
            if k == "创作":
                raise RuntimeError("synthetic interrupted transaction")
            return original(c, k, **kw)

        with patch("jobs.add_run", side_effect=exception), self.assertRaises(RuntimeError):
            jobs.tick(at("07:55"))
        self.assertEqual(self.marker(), initial)
        self.assertEqual(self.runs(), [])
        jobs.tick(at("07:55"))
        self.assertEqual([r["kind"] for r in self.runs()], ["研究", "创作"])

    def test_continuous_workflow_coalesces_duplicates(self):
        self.config(mode="持续", backup_time="03:42", interval=10)
        jobs.tick(at("01:01"))
        jobs.tick(at("21:15"))
        self.assertEqual([r["kind"] for r in self.runs()], ["今日工作流", "备份", "复盘"])
        self.assertTrue(self.runs()[1]["slot"].endswith("T03:42:00+08:00"))
        self.assertGreater(self.marker()["recovery"]["combined"], 100)

    def test_clock_change_and_existing_job(self):
        jobs.tick(at("06:32"))
        job = jobs.enqueue("研究")
        jobs.tick(at("07:01"))
        self.assertTrue(self.marker()["recovery"]["jobs"][0]["joined"])
        self.assertEqual(len(self.runs()), 1)
        with d.engine.begin() as c:
            d.edit(c, d.runs, job, status="完成")
        jobs.tick(at("07:01"))
        self.assertEqual(len(self.runs()), 1)

    def test_interval_is_continuous_across_days(self):
        plan = jobs.schedule(d.DEFAULT | dict(interval=137), at("00:00"))
        slots = [t for t, kind in plan if kind == "全网检索"]
        self.assertTrue(
            all(b - a == timedelta(minutes=137) for a, b in zip(slots[:-1], slots[1:], strict=True))
        )
