"""Capture actual public version counters in three passes. No expected growth or synthetic engagement."""

import shutil
import subprocess
import tempfile

from browser import ART, PY, ROOT, URL, environment, read, start
from playwright.sync_api import expect, sync_playwright


def exercise(browser):
    ctx = browser.new_context(viewport=dict(width=1370, height=1010))
    p = ctx.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    p.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
    p.on("requestfailed", lambda r: errors.append(r.failure) if r.failure != "net::ERR_ABORTED" else None)
    p.set_default_timeout(8500)

    def click(code):
        p.locator(f'[data-do="{code}"]').first.click()

    def snap(name):
        assert p.locator("body").evaluate("e=>e.scrollWidth<=innerWidth+1")
        if p.locator("dialog").is_visible():
            assert p.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        p.screenshot(path=ART / (name + ".png"))

    def change(key, val):
        with p.expect_response("**/api/activity?*") as resp:
            p.select_option("#activity" + key, val)
        assert resp.value.ok
        return resp.value.json()

    try:
        p.goto(URL)
        click("go:2")
        expect(p.locator("#activityControls")).to_be_visible()
        s = read("activity")
        print("before filters", s["total"], s["stats"])
        assert s["total"] >= 8, "可比较版本不足，不能验证完整列表"
        row = s["items"][0]
        assert row["delta"] is not None, "二次采集无可比较读数"
        assert sum(row["breakdown"].values()) == row["value"]
        expect(p.locator(".reading").first).to_contain_text(row["title"])
        snap("activity-board")
        if s["pages"] > 1:
            click("activityPage:2")
            expect(p.locator('#activityRows [data-do="activityPage:1"]')).to_be_visible()
            click("activityPage:1")
            expect(p.locator(".reading").first).to_contain_text(row["title"])
        res = change("Kind", "hn")
        assert res["total"] == 0
        expect(p.locator("#activityRows")).to_contain_text("Hacker News")
        change("Kind", "github")
        change("Days", "1")
        tag = row["tags"][0]
        res = change("Industry", tag)
        assert all(tag in v["tags"] for v in res["items"])
        res = change("Direction", row["direction"])
        assert all(v["direction"] == row["direction"] for v in res["items"])
        p.fill("#activitySearch", row["title"])
        with p.expect_response("**/api/activity?*") as search:
            p.press("#activitySearch", "Enter")
        assert search.value.json()["total"] > 0
        expect(p.locator(".reading").first).to_contain_text(row["title"])
        p.locator('.reading button[data-do^="measure:"]').first.click()
        expect(p.locator("dialog h2").first).to_contain_text("互动读数")
        expect(p.locator("dialog")).not_to_contain_text("未标注")
        expect(p.locator("dialog .observed circle")).to_have_count(row["samples"])
        expect(p.locator("dialog .buckets").first.locator("span")).to_have_count(8)
        snap("activity-record")
        p.locator(f'dialog [data-do="topic:{row["topic"]}"]').click()
        expect(p.locator("dialog .reading").first).to_contain_text(row["title"])
        p.locator('dialog .reading button[data-do^="measure:"]').first.click()
        expect(p.locator("dialog .sampleRead").first).to_be_visible()
        for w in [320, 390]:
            p.set_viewport_size(dict(width=w, height=834))
            snap("activity-point-" + str(w))
        p.locator('dialog .sampleRead button[data-do^="batch:"]').first.click()
        expect(p.locator('dialog [data-do="downloadBatch"]')).to_be_visible()
        click("close")
        click("activityReset")
        expect(p.locator("#activitySearch")).to_have_value("")
        p.locator("#activityControls").evaluate("e=>e.scrollIntoView({block:'start'})")
        for w in [320, 390]:
            p.set_viewport_size(dict(width=w, height=844))
            snap("activity-board-" + str(w))
        assert not errors, errors
        print("PASS · Chromium discrete counters, windows, filtering, topic, batches, mobile")
    except Exception:
        print("errors", errors)
        p.screenshot(path=ART / "activity-error.png")
        raise
    finally:
        ctx.close()


def check(folder):
    server = start(folder)
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium") or None)
            exercise(browser)
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=20)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ART) as folder:
        subprocess.run(
            [PY, "-c", "import sys;sys.path.insert(0,'tests');import activity_live; activity_live.collect()"],
            cwd=ROOT,
            env=environment(folder),
            check=True,
        )
        check(folder)
