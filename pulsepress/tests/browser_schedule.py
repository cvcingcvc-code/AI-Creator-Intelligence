"""Real-clock smoke test of two local jobs, page updates and restart idempotency.

Uses only a disposable database, with every subscription and paid integration disabled.
Run separately with the same Python/Chromium environment as tests/browser.py.
"""

import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from browser import ART, PY, ROOT, URL, environment, read, start
from playwright.sync_api import expect, sync_playwright


def seed(path):
    subprocess.run(
        [
            PY,
            "-c",
            """import db as d
d.init()
with d.engine.begin() as c:
    c.execute(d.sources.update().values(enabled=False))
    d.put(c,d.settings,dict(name="config"),value=dict(paused=True))
""",
        ],
        cwd=ROOT,
        env=environment(path),
        check=True,
    )


def exercise(tmp):
    seed(tmp)
    process = start(tmp)
    errors = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=shutil.which("chromium"))
            page = b.new_page(viewport={"width": 1280, "height": 960})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
            page.goto(URL)
            click = lambda action: page.locator('[data-do="' + action + '"]').first.click()
            click("go:13")
            now = datetime.fromisoformat(read()["now"])
            target = (now + timedelta(seconds=85)).replace(second=0, microsecond=0)
            minute = target.strftime("%H:%M")
            print("scheduled test", now.isoformat(), minute, flush=True)
            page.fill("#interval", "1440")
            page.fill("#backupTime", minute)
            for i in range(6):
                page.fill(
                    "#time" + str(i),
                    (target + timedelta(minutes=(i + 2) * 15) if i != 4 else target).strftime("%H:%M"),
                )
            page.uncheck("#catchUp")
            with page.expect_response("**/api/config"):
                click("config")
            expect(page.locator("#catchUp")).not_to_be_checked()
            cfg = read()["config"]
            assert cfg["backup_time"] == minute and not cfg["catch_up"]
            click("go:12")
            with page.expect_response("**/api/config"):
                click("pause")
            expect(page.locator('[data-do="pause"]')).to_contain_text("暂停自动化")
            before = read("schedule")
            assert [
                r["kind"]
                for r in before["upcoming"]
                if r["at"] == target.isoformat() and r["kind"] in ("整理", "备份")
            ] == ["备份", "整理"]
            expect(page.locator("[data-job] summary").filter(has_text="整理")).to_contain_text(
                "完成", timeout=145000
            )
            expect(page.locator("[data-job] summary").filter(has_text="备份")).to_contain_text("完成")
            page.locator("[data-job] summary").filter(has_text="整理").click()
            expect(page.locator("main")).to_contain_text("未分发")
            page.screenshot(path=ART / "schedule-desktop.png")
            page.set_viewport_size({"width": 360, "height": 844})
            expect(page.locator("aside")).to_have_css("transform", "matrix(1, 0, 0, 1, -230, 0)")
            assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            page.screenshot(path=ART / "schedule-mobile.png")
            page.locator("#scheduleCheck").scroll_into_view_if_needed()
            page.screenshot(path=ART / "schedule-next.png")
            assert not errors, errors
            b.close()
        jobs = [r for r in read()["agent_runs"] if r["kind"] in ("整理", "备份")]
        assert len(jobs) == 2 and all(
            j["slot"].endswith(target.isoformat()) and j["status"] == "完成" for j in jobs
        )
        assert len(list((Path(tmp) / "backups").glob("*.zip"))) == 1
        print("executed", [(j["slot"], j["updated"]) for j in jobs], flush=True)
    finally:
        process.terminate()
        process.wait(15)
    process = start(tmp)
    try:
        after = read()
        assert [r for r in after["agent_runs"] if r["kind"] in ("整理", "备份")] == jobs
        assert not after["publish_records"] and not after["distribution_jobs"] and not after["model_usage"]
        print("Real scheduler and Chromium restart PASS")
    finally:
        process.terminate()
        process.wait(15)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(tmp)
