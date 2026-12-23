"""Live Chromium checks of two drafts referencing a clause from a canonical release."""

import shutil
import subprocess
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from browser import ART, PY, ROOT, URL, environment, read, start
from playwright.sync_api import expect, sync_playwright


def exercise(browser):
    ctx = browser.new_context(viewport=dict(width=1420, height=1020))
    p = ctx.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    p.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
    p.on("requestfailed", lambda r: errors.append(r.failure) if r.failure != "net::ERR_ABORTED" else None)
    p.set_default_timeout(12000)
    p.goto(URL)

    def click(code):
        p.locator(f'[data-do="{code}"]').first.click()

    def run(action):
        with p.expect_response("**/api/run") as result:
            click(action)
        job_id = result.value.json()["id"]
        for _ in range(175):
            job = next(j for j in read("state?compact=true")["agent_runs"] if j["id"] == job_id)
            assert job["status"] != "失败", job["error"]
            if job["status"] == "完成":
                print(job_id, job["log"])
                break
            time.sleep(1)
        else:
            raise AssertionError("任务超时")

    try:
        run("run:全网检索")
        p.reload(wait_until="networkidle")
        click("go:1")
        feed = read("radar?" + urlencode({"order": "评分"}))
        ranked = read()["ranked"]
        assert ranked and feed["total"]

        def reopen():
            p.reload(wait_until="networkidle")
            click("go:1")
            p.fill("#query", title[:32])
            click("search")
            click(f"topic:{tid}")

        change = None
        for t in ranked[:4]:
            tid = t["id"]
            topic = read("topic/" + str(tid))
            title = topic["event"]["title"]
            reopen()
            run("research:" + str(tid))
            updated = read("topic/" + str(tid))
            change = updated["change"]
            if change:
                break
        assert change, "当前采集的候选没有可回读改动"
        print(tid, title, change["key"], change["quote"])
        for platform in ("微信", "小红书"):
            reopen()
            expect(p.locator("dialog .releaseQuote")).to_contain_text(change["quote"])
            if platform == "微信":
                p.locator(".releaseQuote").scroll_into_view_if_needed()
                p.screenshot(path=ART / "release-source.png")
            run(f"write:{tid}:{platform}")
        p.reload(wait_until="networkidle")
        s = read()
        assert len(s["articles"]) == 2 and not any(
            s[k] for k in ("distribution_jobs", "publish_records", "model_usage")
        )
        for i, a in enumerate(s["articles"]):
            aid = a["id"]
            detail = read(f"article/{aid}")
            g = detail["generation"]["context"]
            assert g["change"]["quote"] == change["quote"]
            expected = change["long" if a["platform"] == "微信" else "short"]
            assert expected in g["fact"] and g["fact"] in a["body"]
            assert change["quote"] not in detail["html"]
            print(a["platform"], len(a["body"]), len(detail["assets"]), g["fact"])
            if a["platform"] == "小红书":
                card = next(v for v in detail["assets"] if v["kind"] == "动态")
                assert card["content"] == g["fact"]
                with urlopen(URL + "/api/image/" + str(card["id"]) + ".png", timeout=10) as res:
                    (ART / "release-card.png").write_bytes(res.read())
            click("go:8")
            click(f"edit:{aid}")
            p.locator("#originCard > summary").click()
            expect(p.locator("#originCard .releaseQuote")).to_contain_text(change["quote"])
            p.locator("#originCard .releaseQuote").scroll_into_view_if_needed()
            if i == 1:
                p.screenshot(path=ART / "release-paired.png")
            p.locator("#originCard > summary").click()
            click("facts")
            expect(p.locator("#factBoard .releaseQuote")).to_contain_text(change["quote"])
            for w in (320, 390):
                p.set_viewport_size(dict(width=w, height=844))
                assert p.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
            p.locator("#factBoard .releaseQuote").evaluate("e=>e.scrollIntoView({block:'center'})")
            if i == 0:
                p.screenshot(path=ART / "release-mobile.png")
            p.set_viewport_size(dict(width=1420, height=1020))
            click("close")
        assert not errors, errors
        print("Two release rewrites, frozen evidence, mobile and card PASS")
    except Exception:
        p.screenshot(path=ART / "release-error.png")
        print("browser errors", errors[:4])
        raise
    finally:
        ctx.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ART) as tmp, sync_playwright() as pw:
        subprocess.run(
            [PY, "-c", "import sys; sys.path.insert(0,'tests'); import changes_live;changes_live.seed()"],
            cwd=ROOT,
            env=environment(tmp),
            check=True,
        )
        servers = [start(tmp)]
        try:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium") or None)
            exercise(browser)
            browser.close()
        finally:
            servers[-1].terminate()
            servers[-1].wait(timeout=20)
