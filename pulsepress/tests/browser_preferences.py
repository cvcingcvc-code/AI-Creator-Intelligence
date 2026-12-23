"""Chromium checks for managing synthetic reference works without model or external requests."""

import io
import shutil
import tempfile

from browser import ART, URL, read, start
from browser_offline import setup
from PIL import Image
from playwright.sync_api import expect, sync_playwright


def exercise(browser):
    page = browser.new_page(viewport={"width": 1380, "height": 1040}, device_scale_factor=1)
    page.set_default_timeout(6800)
    errors = []
    page.on("dialog", lambda d: d.accept())
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
    page.on("request", lambda r: errors.append("外部请求") if not r.url.startswith(URL + "/") else None)
    page.on(
        "requestfailed",
        lambda r: errors.append((r.url, r.failure)) if r.failure != "net::ERR_ABORTED" else None,
    )
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    def click(code):
        page.locator(f'[data-do="{code}"]').first.click()

    def snap(name):
        assert page.locator("body").evaluate("(e)=>e.scrollWidth<=innerWidth+1")
        if page.locator("dialog").is_visible():
            assert page.locator("dialog").evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
        page.screenshot(path=ART / (name + ".png"))

    def ready():
        expect(page.locator("#prefResult img")).to_be_visible()
        page.wait_for_function("()=>document.querySelector('#prefResult img')?.naturalWidth>0")

    try:
        page.goto(URL)
        initial = read("article/1")
        click("go:13")
        page.fill("#tokens", "4733")
        page.select_option("#sampleKind", "标题")
        page.select_option("#samplePlatform", "微信")
        page.fill("#styleName", "标题合集")
        data = "自行拟题，仅供测试\n看一眼输入材料\n一张表检查错漏\n纸面练习"
        page.fill("#styleText", data)
        click("style")
        expect(page.locator("#styleSamples")).to_contain_text("问句数 0")
        expect(page.locator("#tokens")).to_have_value("4733")
        assert data.splitlines()[0] not in str(read())
        click("sample:1")
        expect(page.locator("#originalText")).to_have_value(data)
        page.fill("#originalText", "如何核对？")
        page.uncheck("#originalEnabled")
        click("saveSample")
        expect(page.locator("dialog h2").first).to_contain_text("v2")
        expect(page.locator("#originalEnabled")).not_to_be_checked()
        page.locator(".styleRecord summary").click()
        click("sample:1:1")
        expect(page.locator("#originalText")).to_have_value(data)
        expect(page.locator("#originalText")).to_be_disabled()
        click("restoreSample")
        expect(page.locator("dialog h2").first).to_contain_text("v3")
        expect(page.locator("#originalEnabled")).to_be_checked()
        click("close")
        buf = io.BytesIO()
        Image.new("RGB", (320, 300), "#612354").save(buf, "PNG")
        page.set_input_files(
            "#ref", {"name": "合成色块.png", "mimeType": "image/png", "buffer": buf.getvalue()}
        )
        page.fill("#styleName", "合成色板")
        click("style")
        expect(page.locator("#styleSamples")).to_contain_text("合成色板")
        click("sample:2")
        expect(page.locator(".sampleImage")).to_be_visible()
        click("close")
        click("preferences:微信")
        ready()
        page.select_option("#prefTitle", "跟随参考")
        page.select_option("#prefLength", "短标题")
        page.select_option("#prefBlock", "一句一段")
        page.select_option("#prefTheme", "晴空")
        page.fill("#prefGuide", "每个例子只解释一个问题")
        page.uncheck("#prefStats")
        with page.expect_response("**/api/style/rules/**/preview") as preview:
            click("useAccent:#612354")
        assert preview.value.json()["applied"]["title_changed"]
        expect(page.locator("#prefResult")).to_contain_text("陈述优先")
        expect(page.locator("#prefResult")).to_contain_text("原推荐")
        expect(page.locator("#prefResult")).to_contain_text("模型未使用统计")
        ready()
        page.locator("dialog").evaluate("e=>e.scrollTop=0")
        snap("preferences-desk")
        click("ruleSave")
        expect(page.locator("dialog h2").first).to_contain_text("v1")
        ready()
        expect(page.locator("#prefAccent")).to_have_value("#612354")
        expect(page.locator("#prefGuide")).to_have_value("每个例子只解释一个问题")
        assert "每个例子只解释一个问题" not in str(read())
        click("close")
        page.set_viewport_size({"width": 390, "height": 844})
        click("preferences:小红书")
        ready()
        expect(page.locator("#prefTitle")).to_have_value("保持推荐")
        expect(page.locator("#prefGuide")).to_have_value("")
        expect(page.locator(".insightStats")).to_contain_text("0 份")
        snap("preferences-mobile")
        page.select_option("#prefTheme", "米白")
        click("stylePreview")
        expect(page.locator("#prefResult")).to_contain_text("米白")
        page.locator("#prefResult").evaluate("e=>e.scrollIntoView({block:'center'})")
        snap("preferences-mobile-cover")
        click("close")
        click("preferences:微信")
        ready()
        page.locator(".styleRecord summary").click()
        click("preferences:微信:0")
        expect(page.locator("#prefTitle")).to_be_disabled()
        ready()
        click("ruleRestore")
        expect(page.locator("dialog h2").first).to_contain_text("v2")
        ready()
        expect(page.locator("#prefTitle")).to_have_value("保持推荐")
        click("close")
        expect(page.locator("#tokens")).to_have_value("4733")
        # Delay real replies. An earlier config refresh used to reset new references
        # to "通用 / 文章", destroying typed text and the current file selection.
        pending = []

        def hold(route):
            pending.append(route)

        def deliver():
            assert len(pending) == 1
            route = pending.pop()
            response = route.fetch()
            assert response.ok
            route.fulfill(response=response)

        page.route("**/api/state?compact=true", hold, times=1)
        previous = page.locator("#tokens").element_handle()
        with page.expect_request("**/api/state?compact=true"):
            click("config")
        page.select_option("#sampleKind", "标题")
        page.select_option("#samplePlatform", "微信")
        page.fill("#styleName", "延时导入")
        page.set_input_files(
            "#ref", {"name": "集合.md", "mimeType": "text/markdown", "buffer": data.encode()}
        )
        page.fill("#styleText", "未提交的正文")
        deliver()
        page.wait_for_function("node=>!node.isConnected", arg=previous)
        expect(page.locator("#styleText")).to_be_focused()
        expect(page.locator("#styleText")).to_have_value("未提交的正文")
        expect(page.locator("#styleName")).to_have_value("延时导入")
        assert page.locator("#ref").evaluate("node=>node.files[0]?.name") == "集合.md"
        page.route("**/api/style", hold, times=1)
        with page.expect_request("**/api/style"):
            click("style")
        page.fill("#styleName", "下一个标题集")
        page.fill("#styleText", "继续写正文")
        deliver()
        expect(page.locator("#styleSamples")).to_contain_text("延时导入")
        expect(page.locator("#styleText")).to_have_value("继续写正文")
        expect(page.locator("#styleName")).to_have_value("下一个标题集")
        expect(page.locator("#ref")).to_have_value("")
        saved = read("style")["items"][0]
        assert (saved["kind"], saved["platform"]) == ("标题", "微信")
        click("sample:3")
        expect(page.locator("#originalText")).to_have_value(data)
        click("close")
        print("PASS · delayed state and file import preserve platform, kind, focus and pending edits")
        assert read("article/1") == initial
        assert not read()["model_usage"] and not read()["publish_records"] and not read()["distribution_jobs"]
        assert not errors, errors
        print(
            "PASS · offline synthetic preferences, preview, color, scope, version, restore, untouched draft, desktop/mobile"
        )
    except Exception:
        print("errors", errors)
        page.screenshot(path=ART / "preferences-failure.png")
        raise
    finally:
        page.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ART) as tmp:
        setup(tmp)
        proc = start(tmp)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=shutil.which("chromium") or None)
                exercise(browser)
                browser.close()
        finally:
            proc.terminate()
            proc.wait(20)
