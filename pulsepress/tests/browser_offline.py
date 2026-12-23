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
        click("go:10")
        expect(page.locator("#indexPanel")).to_contain_text("全文搜索可用")
        click("libraryExample:0")
        expect(page.locator("#historyResults")).to_contain_text("混合专家")
        page.fill("#query", "之前有没有讲过上下文？")
        click("semantic")
        expect(page.locator("#historyResults")).to_contain_text("已用全文搜索")
        expect(page.locator(".libraryItem")).to_have_count(2)
        page.select_option("#historyPlatform", "小红书")
        page.select_option("#historyDays", "1")
        page.press("#query", "Enter")
        expect(page.locator(".libraryItem")).to_have_count(1)
        expect(page.locator(".libraryItem")).to_contain_text("小红书")
        click("unpublished")
        expect(page.locator("#historyState")).to_have_value("未发布")
        expect(page.locator(".libraryItem")).to_have_count(2)
        click("libraryExample:1")
        expect(page.locator("main h1")).to_contain_text("全球热点雷达")
        expect(page.locator("#duration")).to_have_value("30")
        expect(page.locator("#query")).to_have_value("具身智能")
        click("go:10")
        expect(page.locator("#historyPlatform")).to_be_visible()
        page.fill("#query", "最近 14 天内的 AI 编程热点？")
        click("search")
        expect(page.locator("#duration")).to_have_value("14")
        expect(page.locator("#query")).to_have_value("AI 编程")
        click("go:10")
        click("libraryExample:2")
        expect(page.locator("main h1")).to_contain_text("智能选题中心")
        expect(page.locator("main")).to_contain_text("优先候选")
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
        before = page.request.get(URL + "/api/image/1.png").body()
        click("image:1")
        page.fill("#heading", "这个窗口能记住几件事？")
        page.select_option("#artTheme", "晴空")
        page.select_option("#artSymbol", "声音")
        page.check("#syncColors")
        expect(page.locator("#accent")).to_have_value("#285ab5")
        click("imagePreview")
        expect(page.locator("#imageStatus")).to_contain_text("尚未保存")
        assert page.locator("#imagePreview").get_attribute("src").startswith("data:image/png")
        assert read("article/1")["article"]["rev"] == 2
        page.screenshot(path=ART / "picture-edit.png")
        click("redraw")
        expect(page.locator("dialog>div>h2")).to_contain_text("v3")
        assert before != page.request.get(URL + "/api/image/1.png").body()
        assert all(v["theme"] == "晴空" for v in read("article/1")["assets"])
        assert read("article/1")["assets"][0]["motif"] == "声音"
        page.fill("#title", "保留我的输入")
        click("compare:1")
        expect(page.locator("#compareView")).to_contain_text("未保存的输入")
        expect(page.locator('[data-do="restore:1:图文"]')).to_have_count(0)
        page.keyboard.press("Escape")
        expect(page.locator("#title")).to_have_value("保留我的输入")
        page.fill("#title", read("article/1")["article"]["title"])
        click("compare:1")
        expect(page.locator("#compareView .paragraphDiff").first).to_be_visible()
        expect(page.locator("#compareView")).to_contain_text("图上标题")
        expect(page.locator("#compareView img")).to_have_count(2)
        page.screenshot(path=ART / "picture-diff.png")
        click("restore:1:图文")
        expect(page.locator("dialog>div>h2")).to_contain_text("v4")
        expect(page.locator("#title")).to_have_value(data["article"]["title"])
        assert before == page.request.get(URL + "/api/image/1.png").body()
        page.locator(".draftMark summary").click()
        page.fill("#articleMark", "合成水印")
        click("saveMark")
        expect(page.locator("dialog>div>h2")).to_contain_text("v5")
        assert read("article/1")["watermark"] == "合成水印"
        click("compare:4")
        expect(page.locator("#compareView")).to_contain_text("已变化")
        click("restore:4:配图")
        expect(page.locator("dialog>div>h2")).to_contain_text("v6")
        assert before == page.request.get(URL + "/api/image/1.png").body()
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
        click("move:4:1")
        expect(page.locator("dialog>div>h2")).to_contain_text("v2")
        assert read("article/2")["assets"][2]["id"] == 4
        click("compare:1")
        expect(page.locator("#compareView")).to_contain_text("顺序")
        assert page.locator("dialog").evaluate("(el)=>el.scrollWidth<=el.clientWidth+1")
        page.screenshot(path=ART / "mobile-gallery.png")
        click("restore:1:配图")
        expect(page.locator("dialog>div>h2")).to_contain_text("v3")
        assert read("article/2")["assets"][1]["id"] == 4
        click("image:3")
        page.select_option("#artTheme", "深蓝")
        click("imagePreview")
        expect(page.locator("#imageStatus")).to_contain_text("尚未保存")
        assert page.locator("dialog").evaluate("(el)=>el.scrollWidth<=el.clientWidth+1")
        page.screenshot(path=ART / "mobile-illustration.png")
        click("redraw")
        expect(page.locator("dialog>div>h2")).to_contain_text("v4")
        assets = read("article/2")["assets"]
        assert assets[0]["theme"] == "深蓝" and all(v["theme"] == "薄荷" for v in assets[1:])
        click("close")
        page.locator("#hamb").click()
        click("go:10")
        page.fill("#query", "哪些内容写过但还没有发布？")
        page.press("#query", "Enter")
        expect(page.locator("#historyResults")).to_contain_text("未发布")
        expect(page.locator(".libraryItem")).to_have_count(2)
        assert page.locator("body").evaluate("e=>e.scrollWidth<=innerWidth+1")
        page.screenshot(path=ART / "library-offline.png")
        assert not read()["model_usage"]
        assert not read()["publish_records"] and not read()["distribution_jobs"]
        assert not errors, errors
        print(
            "PASS · synthetic only, offline UI, unsaved preview, diff, undo, clipboard HTML with PNG, gallery preview/compare/restore, watermark, mobile sort"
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
