"""Synthetic workspace for quick Chromium checks. No collection, external API or public write."""

import shutil
import subprocess
import tempfile

from browser import ART, PY, ROOT, URL, edit_checks, environment, read, start
from playwright.sync_api import expect, sync_playwright


def setup(path):
    subprocess.run([PY, "tests/sample_workspace.py"], cwd=ROOT, env=environment(path), check=True)


def example(b):
    ctx = b.new_context(
        viewport={"width": 1280, "height": 960},
        permissions=["clipboard-read", "clipboard-write"],
        accept_downloads=True,
    )
    errors = []
    page = ctx.new_page()
    page.on("dialog", lambda d: d.accept())
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: errors.append(f"{r.url} {r.status}") if r.status >= 400 else None)
    page.on(
        "requestfailed",
        lambda r: errors.append((r.url, r.failure)) if r.failure != "net::ERR_ABORTED" else None,
    )
    page.on("request", lambda r: errors.append("外部请求") if not r.url.startswith(URL + "/") else None)
    page.set_default_timeout(8000)
    page.goto(URL)

    def click(code):
        page.locator(f'[data-do="{code}"]').first.click()

    try:
        click("go:5")
        click("edit:1")
        data = read("article/1")
        page.fill("#title", "浏览器保存 · 合成测试")
        edit_checks(page, click, data, "synthetic-paragraph.png")
        click("save")
        expect(page.locator("dialog>div>h2")).to_contain_text("v2")
        click("copy:html")
        expect(page.locator("#toast")).to_contain_text("已复制图文排版")
        html = page.evaluate(
            "async()=>{const items=await navigator.clipboard.read();return (await items[0].getType('text/html')).text()}"
        )
        assert "data:image/png" in html and "合成测试" in html
        click("close")
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#hamb").click()
        click("go:6")
        click("edit:2")
        page.locator("#body").evaluate("(el)=>{el.focus();el.setSelectionRange(0,0)}")
        click("rewrite")
        expect(page.locator("#suggestion")).to_be_visible()
        page.select_option("#rewriteMode", "解释术语")
        expect(page.locator("#rewriteResult")).to_contain_text("本地建议")
        click("discardProposal")
        click("preview")
        expect(page.locator(".slideStrip img")).to_have_count(7)
        page.keyboard.press("Escape")
        expect(page.locator("#livePreview")).to_have_count(0)
        assert not read()["publish_records"] and not read()["distribution_jobs"]
        assert not errors, errors
        print(
            "PASS · synthetic only, offline UI, unsaved preview, diff, undo, clipboard HTML with PNG, mobile"
        )
    except Exception:
        print("errors", errors)
        page.screenshot(path=ART / "offline-failure.png")
        raise
    finally:
        ctx.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ART) as path:
        setup(path)
        proc = start(path)
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(executable_path=shutil.which("chromium") or None)
                example(browser)
                browser.close()
        finally:
            proc.terminate()
            proc.wait(25)
