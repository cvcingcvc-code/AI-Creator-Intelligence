"""Real original feed checks in an isolated workspace. Never expects a particular public domain to work."""

import shutil
import subprocess
import tempfile
import time

from browser import ART, PY, ROOT, URL, environment, read, start
from playwright.sync_api import expect, sync_playwright


def run(browser):
    context = browser.new_context(
        viewport=dict(width=1400, height=1024), permissions=["clipboard-read", "clipboard-write"]
    )
    p = context.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    p.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    p.on(
        "requestfailed", lambda req: errors.append(req.failure) if req.failure != "net::ERR_ABORTED" else None
    )

    def click(action):
        p.locator(f'[data-do="{action}"]:visible').first.click()

    try:
        p.goto(URL, wait_until="networkidle")
        click("go:1")
        click("radarTab:来源")
        click("initialAccess")
        expect(p.locator("#accessItems article")).to_have_count(13)
        original = read("source-access")
        assert original["checked"] == 0 and original["enabled"] == 13
        assert not p.locator("#sourceHosts").count()
        for index in range(2):
            with p.expect_response(lambda r: r.url.endswith("/api/run")) as res:
                click("recheckGroup:原有订阅复测")
            job = res.value.json()["id"]
            for _ in range(180):
                current = next(v for v in read()["agent_runs"] if v["id"] == job)
                if current["status"] in ("完成", "失败"):
                    break
                time.sleep(1)
            else:
                raise AssertionError("等待原有订阅超时")
            print(current["status"], current["log"])
            access = read("source-access")
            assert access["checked"] == 13 == access["direct"] + access["backup"] + access["no_data"]
            if current["status"] != "完成":
                assert access["no_data"] == 13
            if index:
                assert all(r["previous"] for r in access["items"])
                click("collections")
                p.locator('dialog [data-do="initialAccess"]').click()
            else:
                click("initialAccess")
            expect(p.locator("#accessItems article")).to_have_count(13)
            denied = access["proxy_hosts"]
            if denied:
                listed = p.locator("#sourceHosts").input_value().splitlines()
                assert listed == denied and all("/" not in h and ":" not in h for h in denied)
                click("copy:sourceHosts")
                assert p.evaluate("navigator.clipboard.readText()").splitlines() == denied
            else:
                assert not p.locator("#sourceHosts").count()
            print(
                index + 1,
                access["direct"],
                "primary",
                access["backup"],
                "alternate",
                len(denied),
                "denied hosts",
            )
        expect(p.locator("#accessItems")).to_contain_text("上次")
        p.screenshot(path=ART / "initial-access.png")
        for width in (320, 390):
            p.set_viewport_size(dict(width=width, height=844))
            assert p.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
        p.screenshot(path=ART / "initial-access-mobile.png")
        p.locator("#accessItems article").filter(has_text="arXiv").locator("button").first.click()
        expect(p.locator("dialog")).to_contain_text("rss.arxiv.org")
        s = read()
        assert not any(s[k] for k in ("articles", "distribution_jobs", "model_usage"))
        assert not errors, errors
        print("Primary vs alternate, clipboard and mobile PASS")
    except Exception:
        p.screenshot(path=ART / "initial-access-error.png")
        print("errors", errors[:3])
        raise
    finally:
        context.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ART) as folder, sync_playwright() as pw:
        subprocess.run(
            [
                PY,
                "-c",
                """import db as d
d.init()
with d.engine.begin() as c:
 d.put(c,d.settings,dict(name="config"),value=dict(paused=True))
""",
            ],
            cwd=ROOT,
            env=environment(folder),
            check=True,
        )
        proc = start(folder)
        try:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium") or None)
            run(browser)
            browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=20)
