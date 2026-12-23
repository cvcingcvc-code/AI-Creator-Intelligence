"""Real Playwright test against an explicitly named, local, zero-cost OpenAI-compatible server."""

import argparse
import os
import re
import shutil
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from browser import ART, PY, ROOT, URL, port, read, wait_for_run
from playwright.sync_api import expect, sync_playwright


def check_browser(b, model):
    ctx = b.new_context(viewport=dict(width=1360, height=980))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
    page.on("requestfailed", lambda r: errors.append(r.failure) if r.failure != "net::ERR_ABORTED" else None)
    page.goto(URL)

    def click(code):
        page.locator(f'[data-do="{code}"]').first.click()

    click("go:13")
    expect(page.locator("#modelSection")).to_contain_text("未设置每日 Token 上限")
    page.fill("#tokens", "20000")
    click("config")
    expect(page.locator("#modelSection")).to_contain_text("可请求")
    expect(page.locator("#toast")).not_to_have_class("visible", timeout=7000)
    page.screenshot(path=ART / "models.png")
    click("modelHelp")
    expect(page.locator("dialog")).to_contain_text("PULSE_ENABLE_LOCAL")
    click("close")
    for role in ("TEXT", "REVIEW"):
        click("model:" + role)
        expect(page.locator("dialog")).to_contain_text(model)
        click("modelProbe:" + role)
        expect(page.locator("#probeResult")).to_contain_text("目录可见")
        assert read("models")["usage"]["requests"] == (0 if role == "TEXT" else 1)
        click("modelTrial:" + role)
        expect(page.locator("#probeResult")).to_contain_text("本地测试", timeout=110000)
        response = page.locator("#probeResult .muted").inner_text()
        assert len(response) > 7 and re.search(r"[\u4e00-\u9fff]", response)
        print(role, "actual response characters", len(response), flush=True)
        if role == "TEXT":
            page.screenshot(path=ART / "model-detail.png")
        else:
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
            page.screenshot(path=ART / "model-mobile.png")
        click("close")
    click("model:TEXT")
    page.select_option("#modelChoice", label="停用该角色")
    click("modelSelect:TEXT")
    expect(page.locator("#modelSection")).to_contain_text("角色已停用")
    assert read("models")["roles"][0]["slot"] == "disabled"
    click("model:TEXT")
    page.select_option("#modelChoice", index=0)
    click("modelSelect:TEXT")
    expect(page.locator("#modelSection")).not_to_contain_text("角色已停用")
    summary = read("models")
    assert len([r for r in summary["roles"] if r["ready"]]) == 2
    assert (
        summary["usage"]["requests"] == 2 and summary["usage"]["tokens"] > 0 and summary["usage"]["cost"] == 0
    )
    assert not errors, errors
    print("directory, generation, review, disable, reselect PASS", summary["usage"])
    ctx.close()


def author(b, model):
    ctx = b.new_context(viewport=dict(width=1360, height=980))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
    page.on("requestfailed", lambda r: errors.append(r.failure) if r.failure != "net::ERR_ABORTED" else None)
    page.goto(URL)

    def click(code):
        page.locator(f'[data-do="{code}"]').first.click()

    click("go:13")
    page.fill("#tokens", "100000")
    page.fill("#limits", "10,4,2,1,1")
    page.select_option("#writing_mode", "自动")
    with page.expect_response("**/api/config"):
        click("config")
    expect(page.locator("#modelSection")).to_contain_text("可请求")
    # Never use a real creator's work in this test. The original must stay outside the prompts.
    expect(page.locator("#tokens")).to_have_value("100000")
    page.select_option("#sampleKind", "标题")
    page.select_option("#samplePlatform", "微信")
    page.fill("#styleName", "测试偏好")
    page.fill("#styleText", "一枚模拟的蓝色扣子\n只保留数字\n留一行核对\n另存一份")
    click("style")
    expect(page.locator("#styleSamples")).to_contain_text("测试偏好")
    sample = read("style")["items"][0]
    assert sample["kind"] == "标题" and sample["platform"] == "微信", sample
    print("verified platform", sample["platform"], sample["kind"], flush=True)
    click("preferences:微信")
    expect(page.locator("#prefResult img")).to_be_visible()
    page.select_option("#prefTheme", "晴空")
    page.select_option("#prefTitle", "跟随参考")
    page.select_option("#prefBlock", "短段落")
    page.fill("#prefGuide", "从一个具体的问题入手")
    click("ruleSave")
    expect(page.locator("dialog h2").first).to_contain_text("v1")
    expect(page.locator("#prefResult img")).to_be_visible()
    click("close")
    click("go:0")
    click("run:今日工作流")
    wait_for_run("今日工作流")
    state = read()
    assert len(state["articles"]) == 2
    page.reload(wait_until="networkidle")
    click("go:8")
    for a in state["articles"]:
        aid = a["id"]
        article = read(f"article/{aid}")
        origin = article["generation"]
        assert origin["context"]["fact"] in a["body"] and a["fact_check"] == "待核验"
        wx = a["platform"] == "微信"
        assert origin["context"]["style_count"] == int(wx), (a["platform"], origin["context"]["style_count"])
        assert origin["context"]["style"]["rev"] == int(wx)
        assert {v["theme"] for v in article["assets"]} == ({"晴空"} if wx else {"薄荷"})
        assert "一枚模拟的蓝色扣子" not in str(article) and "从一个具体的问题入手" not in str(article)
        assert article["review"]["result"]["model"] == model
        assert origin["checks"]["call"]["model"] == model
        click(f"edit:{aid}")
        page.locator("#originCard > summary").click()
        expect(page.locator("#originCard")).to_contain_text(model)
        expect(page.locator(".reviewmeta")).to_contain_text(model)
        expect(page.locator("#originCard")).to_contain_text(origin["method"])
        page.screenshot(path=ART / f"author-{aid}.png")
        print(a["platform"], origin["method"], origin["checks"], article["review"]["result"], flush=True)
        if a["platform"] == "微信":
            current = page.input_value("#body")
            page.locator("#body").evaluate("(e)=>{e.focus();e.setSelectionRange(0,0)}")
            click("rewrite")
            expect(page.locator("#suggestion")).to_be_visible()
            with page.expect_response("**/api/rewrite", timeout=115000) as response:
                click("askModel")
            update = response.value.json()
            assert update["call"]["model"] == model and update["call"]["cost"] == 0
            assert update["call"]["state"] == "成功"
            print("real local rewrite", update["method"], update["message"], flush=True)
            expect(page.locator("#rewriteResult")).to_contain_text(model)
            click("discardProposal")
            assert page.input_value("#body") == current and read(f"article/{aid}")["article"]["rev"] == 1
        click("close")
    click("run:批量审核")
    wait_for_run("批量审核")
    summary = read("models")["usage"]
    assert summary["requests"] == 7 and summary["cost"] == 0 and summary["tokens"] > 0
    assert not read()["distribution_jobs"] and not read()["publish_records"]
    assert not errors, errors
    print("real local author, review, repeat, manual boundary PASS", summary)
    ctx.close()


def exercises(b, model):
    ctx = b.new_context(viewport=dict(width=390, height=844))
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda err: errors.append(err.text) if err.type == "error" else None)
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
    page.goto(URL)

    def click(code):
        page.locator(f'[data-do="{code}"]').first.click()

    page.locator("#hamb").click()
    click("go:13")
    page.fill("#tokens", "75000")
    with page.expect_response("**/api/config"):
        click("config")
    expect(page.locator("#modelSection")).to_contain_text("可请求")
    before = read("models")["usage"]
    for role, count in (("TEXT", 2), ("REVIEW", 4)):
        click("model:" + role)
        click("modelExercise:" + role)
        result = page.locator("#exerciseResult")
        expect(result).to_contain_text("本轮测试完成", timeout=420000)
        expect(result).to_contain_text("未执行 0")
        expect(result).to_contain_text(model)
        assert result.locator(".tag").count() == count
        assert page.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
        result.scroll_into_view_if_needed()
        print("exercise", role, result.inner_text().replace("\n", " "), flush=True)
        page.screenshot(path=ART / f"exercise-{role}.png")
        click("close")
    after = read("models")["usage"]
    assert not errors, errors
    assert (
        after["requests"] - before["requests"] == 6
        and after["cost"] == 0
        and after["tokens"] > before["tokens"]
    )
    print("fixed local diagnostics UI PASS", {k: after[k] - before[k] for k in after})
    ctx.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--author", action="store_true", help="增加真实采集与两篇自动创作，全程仅访问本机模型"
    )
    parser.add_argument("--exercise", action="store_true", help="另做六道本机固定样题")
    args = parser.parse_args()
    parsed = urlsplit(args.url)
    if (
        parsed.scheme not in ("http", "https")
        or parsed.hostname not in ("127.0.0.1", "::1", "localhost")
        or not parsed.port
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        parser.error("必须指定本机回环地址和端口，不允许外部模型")
    with tempfile.TemporaryDirectory(dir=ART) as data:
        env = dict(
            os.environ,
            PULSE_PORT=str(port),
            PULSE_DATA=data,
            PULSE_DATABASE_URL="",
            PULSE_PASSWORD="",
            PULSE_ENABLE_LOCAL="1",
            PULSE_ENABLE_PAID="",
            WECHAT_APPID="",
            WECHAT_SECRET="",
            SEARCH_API_KEY="",
        )
        for role in ("TEXT", "REVIEW", "EMBED", "IMAGE"):
            for option in ("API_KEY", "BASE_URL", "MODEL", "MODELS", "PROVIDER"):
                env[role + "_" + option] = ""
                env[role + "_ALT_" + option] = ""
        for role in ("TEXT", "REVIEW"):
            env.update(
                {role + "_BASE_URL": args.url, role + "_MODEL": args.model, role + "_PROVIDER": "local"}
            )
        p = subprocess.Popen([PY, "main.py"], env=env, cwd=ROOT, stdout=subprocess.DEVNULL)
        try:
            for _ in range(70):
                try:
                    if read():
                        break
                except OSError:
                    time.sleep(0.2)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=shutil.which("chromium") or None)
                check_browser(browser, args.model)
                if args.author:
                    author(browser, args.model)
                if args.exercise:
                    exercises(browser, args.model)
                browser.close()
        finally:
            p.terminate()
            p.wait(25)


if __name__ == "__main__":
    main()
