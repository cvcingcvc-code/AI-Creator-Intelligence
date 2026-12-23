"""Run with system Playwright, the app venv and Chromium. No credentials required."""

import io
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
import zipfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
ART = ROOT / "test-results"
ART.mkdir(exist_ok=True)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
URL = f"http://127.0.0.1:{port}"


def read(path="state"):
    with urlopen(URL + "/api/" + path, timeout=30) as r:
        return json.load(r)


def environment(path):
    env = dict(
        os.environ,
        PULSE_PORT=str(port),
        PULSE_DATA=str(path),
        PULSE_PASSWORD="",
        PULSE_DATABASE_URL="",
        PULSE_ENABLE_PAID="",
        PULSE_ENABLE_LOCAL="",
        SEARCH_API_KEY="",
        WECHAT_SECRET="",
        WECHAT_APPID="",
    )
    for role in ("TEXT", "REVIEW", "EMBED", "IMAGE"):
        for opt in ("API_KEY", "BASE_URL", "MODEL", "PROVIDER", "MODELS", "USD_PER_MILLION", "USD_EACH"):
            env[role + "_" + opt] = ""
            env[role + "_ALT_" + opt] = ""
    return env


def start(path):
    p = subprocess.Popen([PY, "main.py"], cwd=ROOT, env=environment(path), stdout=subprocess.DEVNULL)
    for _ in range(90):
        try:
            read()
            return p
        except OSError:
            time.sleep(0.25)
    p.terminate()
    raise RuntimeError("server did not start")


def save_collection(job, directory=ART):
    """Persist only sanitized diagnostics when the isolated browser workspace goes away."""
    records = read("collections")["items"]
    batch = next((v for v in records if v["job"] == job["id"]), None)
    if not batch:
        raise AssertionError("采集任务没有对应的批次记录")
    result = read("collections/" + str(batch["id"]))
    name = "collection-" + result["current"]["batch"] + ".json"
    (directory / name).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print("collection", name, result["current"]["summary"]["problems"], result["changes"], flush=True)
    return result


def wait_for_run(kind):
    for _ in range(180):
        jobs = [j for j in read()["agent_runs"] if j["kind"] == kind]
        if jobs and jobs[0]["status"] == "完成":
            print(jobs[0]["log"], flush=True)
            if kind in ("今日工作流", "全网检索", "来源复测", "原有订阅复测", "临时失败补采"):
                save_collection(jobs[0])
            return
        assert not jobs or jobs[0]["status"] != "失败", jobs[0]
        time.sleep(1)
    raise TimeoutError(kind)


def radar_checks(page, click, state):
    health = state["source_health"]
    assert len(health["publishers"]) >= 15, health
    print(
        "verified publishers",
        len(health["publishers"]),
        "hosts",
        len(health["hosts"]),
        "subscriptions",
        health["available"],
    )
    assert health["available"] == health["direct"] + health["fallback"]
    assert health["available"] + health["empty"] + health["failed"] == health["enabled"]
    assert state["intelligence"]["total"] == read("radar")["total"]
    assert min(600, state["intelligence"]["total"]) <= len(state["events"]) <= state["intelligence"]["total"]
    click("go:1")
    expect(page.locator("#results article")).to_have_count(20)
    click("radarPage:2")
    expect(page.locator("#results").get_by_text("2 / ", exact=False).first).to_be_visible()
    page.locator("#category").select_option("论文")
    expect(page.locator("#results article").first).to_contain_text("论文")
    page.screenshot(path=ART / "radar.png")
    journal = next(s for s in state["sources"] if s["name"] == "TACL · 2026")
    if journal["count"]:
        page.locator("#origin").select_option(str(journal["id"]))
        item = read("radar?" + urlencode({"category": "论文", "source": journal["id"]}))["items"][0]
        target = item["topic"]
        expect(page.locator("#results")).to_contain_text(item["title"])
        click("topic:" + str(target))
        expect(page.locator("dialog")).to_contain_text("署名 · ")
        expect(page.locator("dialog")).to_contain_text("论文库收录日期")
        click("research:" + str(target))
        wait_for_run("指定研究")
        data = read("topic/" + str(target))
        result = data["note"]["evidence"][0]
        assert result["verified"] and result["byline"] and "同源" in result["status"]
        for key in ["byline", "doi"]:
            if result.get(key):
                assert read("radar?" + urlencode({"q": result[key].split("、")[0]}))["total"] > 0
        print("ACL verified", result["status"], flush=True)
        click("topic:" + str(target))
        expect(page.locator("dialog")).to_contain_text(result["status"])
        page.locator("dialog").get_by_text("来源与核验", exact=True).first.scroll_into_view_if_needed()
        page.screenshot(path=ART / "paper-evidence.png")
        click("close")
    sampled = next(s for s in state["sources"] if s["name"] == "ACL · 2026 论文选读")
    if sampled["count"]:
        page.locator("#origin").select_option(str(sampled["id"]))
        item = read("radar?" + urlencode({"category": "论文", "source": sampled["id"]}))["items"][0]
        expect(page.locator("#results")).to_contain_text(item["title"])
        click("topic:" + str(item["topic"]))
        expect(page.locator("dialog")).to_contain_text("抽样范围")
        expect(page.locator("dialog")).to_contain_text("192 KiB")
        clicks = read("topic/" + str(item["topic"]))["citations"]
        ref = next(r for r in clicks if r["name"] == sampled["name"])
        if ref.get("doi"):
            assert read("radar?" + urlencode({"q": "https://doi.org/" + ref["doi"]}))["total"] > 0
        click("close")
    click("radarReset")
    for mode, key in (("中英对照", "parallel"), ("双语待核", "parallel_warning")):
        found = read("radar?" + urlencode({"evidence": mode}))
        print("edition", mode, found["total"])
        if not found["total"]:
            continue
        record = found["items"][0]
        pair = record[key]
        page.locator("#signal").select_option(mode)
        expect(page.locator("#results .languagePair").first).to_contain_text(pair["title"])
        assert read("radar?" + urlencode({"q": pair["title"][:40]}))["total"]
        click("topic:" + str(record["topic"]))
        panel = page.locator("dialog .languagePair").first
        expect(panel).to_contain_text("同源材料")
        expect(panel.locator("a")).to_have_attribute("href", pair["url"])
        if pair["warning"]:
            expect(panel).to_contain_text(pair["warning"])
        page.set_viewport_size({"width": 360, "height": 844})
        panel.scroll_into_view_if_needed()
        assert page.locator("dialog").evaluate("(el)=>el.scrollWidth<=el.clientWidth+1")
        page.screenshot(path=ART / (key + "-mobile.png"))
        page.set_viewport_size({"width": 1440, "height": 960})
        click("close")
    click("radarReset")
    for source, field in [
        ("LeRobot", "机器人与具身智能"),
        ("AI-Trader · 项目动态", "AI 金融"),
        ("RAGFlow · 项目动态", "AI 搜索与 GEO"),
    ]:
        registered = next(s for s in state["sources"] if s["name"] == source)
        if not registered["count"]:
            print("本轮无材料", source)
            continue
        params = {"source": registered["id"], "industry": field}
        snapshot = read("radar?" + urlencode(params))
        assert snapshot["total"] > 0, (source, field)
        page.locator("#industry").select_option(field)
        page.locator("#origin").select_option(str(registered["id"]))
        entry = next((i for i in snapshot["items"] if i["notice"]), snapshot["items"][0])
        title = page.locator(f'#results button.title[data-do="topic:{entry["topic"]}"]')
        expect(title).to_contain_text(entry["title"])
        if entry["notice"]:
            pair = title.locator("xpath=ancestor::article").locator(".languagePair")
            expect(pair.locator("a")).to_have_count(2)
            expect(pair.locator("a").first).to_have_attribute("href", entry["notice"]["url"])
            expect(pair.locator("a").last).to_have_attribute("href", entry["parallel"]["url"])
            assert len(entry["coverage"]["owners"]) == 1
            pair.scroll_into_view_if_needed()
            page.screenshot(path=ART / "notice-and-release.png")
        title.click()
        expect(page.locator("dialog")).to_contain_text("项目所属领域 · " + field)
        click("close")
        print("project scope", source, field, snapshot["total"], "paired with release", bool(entry["notice"]))
        click("radarReset")
    page.locator("#query").fill("Claude Code")
    click("search")
    expect(page.locator("#results")).to_contain_text("Claude Code")
    expect(page.locator("#query")).to_have_value("Claude Code")
    page.locator("#signal").select_option("多条记录")
    expect(page.locator("#results article").first).to_contain_text("条出处")
    page.locator("article button.title").first.click()
    expect(page.locator("dialog")).to_contain_text("归并依据")
    expect(page.locator("dialog")).to_contain_text("同")
    page.screenshot(path=ART / "event.png")
    click("close")
    click("coverage")
    expect(page.locator("dialog")).to_contain_text("实际下载主机")
    click("close")
    click("radarTab:来源")
    expect(page.locator("#sourceList .srcrow")).to_have_count(len(state["sources"]))
    page.screenshot(path=ART / "sources.png")
    page.select_option("#sourceStatus", "原有订阅")
    expect(page.locator("#sourceList .srcrow")).to_have_count(13)
    by_name = {s["name"]: s for s in state["sources"] if s["initial"]}
    inspected = 0
    print("related channels", {s["name"]: (s["leads"], len(s["companions"])) for s in by_name.values()})
    for name in ["机器之心", "Hacker News", "OpenAI", "arXiv · AI"]:
        src = by_name[name]
        if not src["leads"]:
            continue
        sid = str(src["id"])
        actual = read("source/" + sid + "/leads")
        assert len(actual) == min(10, src["leads"])
        click("diagnose:" + sid)
        rows = page.locator("dialog .leadDetails .item")
        expect(rows).to_have_count(len(actual))
        for elt, rec in zip(rows.all(), actual, strict=True):
            expect(elt).to_contain_text(rec["destination"]["host"])
            expect(elt).to_contain_text(rec["destination"]["hint"])
            expect(elt).to_contain_text(rec["result"])
            if rec["paper"]:
                expect(elt).to_contain_text("按编号查论文")
        if src["companions"]:
            expect(page.locator("dialog")).to_contain_text("同一机构的其他公开材料")
        if name == "OpenAI":
            page.set_viewport_size({"width": 360, "height": 804})
            rows.first.scroll_into_view_if_needed()
            assert page.locator("dialog").evaluate("(el)=>el.scrollWidth<=el.clientWidth+1")
            page.screenshot(path=ART / "origins-mobile.png")
            rows.first.locator("button").click()
            expect(page.locator("dialog")).to_contain_text("归并依据")
            expect(page.locator("dialog")).to_contain_text(actual[0]["destination"]["hint"])
            page.set_viewport_size({"width": 1440, "height": 960})
        click("close")
        inspected += 1
    print("real index panels", inspected)
    page.select_option("#sourceStatus", "全部")
    page.fill("#sourceQuery", "Hugging Face")
    target = next(s for s in state["sources"] if s["name"] == "Hugging Face")
    click("diagnose:" + str(target["id"]))
    expect(page.locator("dialog")).to_contain_text("最近读取路径")
    if target["leads"]:
        expect(page.locator("dialog")).to_contain_text("其他渠道收录的相关线索")
    if target["check"].get("fallback"):
        expect(page.locator("dialog")).to_contain_text("官方备用渠道")
    click("close")
    page.fill("#sourceQuery", "Mistral AI SDK")
    s = next(s for s in state["sources"] if s["name"] == "Mistral AI SDK")
    sid = str(s["id"])
    click("diagnose:" + sid)
    before = len(read("source/" + sid + "/checks"))
    click("recheck:" + sid)
    wait_for_run("来源复测")
    assert len(read("source/" + sid + "/checks")) == before + 1
    assert read("source/" + sid + "/checks")[0]["qualified"] > 0
    click("diagnose:" + sid)
    click("fromSource:" + sid)
    expect(page.locator("#results article").first).to_contain_text("Mistral")
    page.set_viewport_size({"width": 390, "height": 844})
    click("radarTab:来源")
    page.fill("#sourceQuery", "")
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    expect(page.locator("#toast")).not_to_have_class("visible")
    page.screenshot(path=ART / "sources-mobile.png")
    click("diagnose:" + sid)
    assert page.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
    click("close")
    click("collections")
    expect(page.locator("#collectionRows .collectionRow")).to_have_count(3)
    page.select_option("#collectionScope", "全量采集")
    expect(page.locator("#collectionRows .collectionRow")).to_have_count(2)
    assert page.locator("dialog").evaluate("(el)=>el.scrollWidth<=el.clientWidth+1")
    page.screenshot(path=ART / "collections-mobile.png")
    page.locator("#collectionRows .collectionRow button.title").first.click()
    expect(page.locator("dialog")).to_contain_text("与 #1")
    page.select_option("#batchStatus", "原有订阅")
    expect(page.locator("#batchRows .batchSource")).to_have_count(13)
    page.fill("#batchSearch", "Hugging Face")
    expect(page.locator("#batchRows .batchSource")).to_have_count(1)
    page.locator(".batchSource summary").click()
    assert page.locator("dialog").evaluate("(el)=>el.scrollWidth<=el.clientWidth+1")
    with page.expect_download() as dl:
        click("downloadBatch")
    result = json.loads(dl.value.path().read_text(encoding="utf8"))
    assert result["current"]["id"] == 2 and result["previous"]["id"] == 1
    assert result["current"]["summary"]["total"] == len(result["items"]) == health["enabled"]
    assert sum(r["original"] for r in result["items"]) == 13
    page.set_viewport_size({"width": 1440, "height": 980})
    page.locator("dialog").evaluate("el=>el.scrollTop=0")
    page.screenshot(path=ART / "collection-detail.png")
    click("collectionPage:1")
    expect(page.locator("#collectionScope")).to_have_value("全量采集")
    click("recheckGroup:原有订阅复测")
    wait_for_run("原有订阅复测")
    rec = read("collections")["items"][0]
    assert rec["scope"] == "原有订阅复测" and rec["summary"]["total"] == 13
    assert read("collections/" + str(rec["id"]))["previous"]["id"] == 2
    assert len(read("collections?" + urlencode({"scope": "全量采集"}))["items"]) == 2
    page.set_viewport_size({"width": 390, "height": 844})
    click("radarTab:事件")
    click("radarReset")
    expect(page.locator("#results article")).to_have_count(20)
    assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    page.screenshot(path=ART / "radar-mobile.png")
    page.set_viewport_size({"width": 1440, "height": 980})


def edit_checks(page, click, data, screenshot="paragraph.png"):
    a = data["article"]
    body = page.locator("#body")
    original = body.input_value()

    def select(text):
        assert text in body.input_value(), text[:20]
        body.evaluate(
            "(el,s)=>{const p=el.value.indexOf(s);el.focus();el.setSelectionRange(p,p+s.length)}", text
        )

    select(data["generation"]["context"]["fact"])
    click("rewrite")
    expect(page.locator("#rewriteResult")).to_contain_text("资料保护")
    expect(page.locator("#suggestion")).to_have_count(0)
    click("discardProposal")
    line = "在这个过程中，请先对照原文进行检查。再决定这句话该怎么写。"
    body.fill(line + "\n\n" + original)
    select(line)
    click("rewrite")
    expect(page.locator("#suggestion")).to_have_value("这时，请先对照原文检查。再决定这句话该怎么写。")
    assert page.locator(".paragraphDiff del").count() >= 1
    page.screenshot(path=ART / screenshot)
    click("acceptProposal")
    assert body.input_value().startswith("这时，")
    click("undoEdit")
    assert body.input_value() == line + "\n\n" + original
    select(line)
    click("rewrite")
    page.select_option("#rewriteMode", "拆分长句")
    expect(page.locator("#suggestion")).to_have_value(line.replace("。再", "。\n\n再"))
    page.fill("#suggestion", "手动调整的候选文本。")
    click("discardProposal")
    assert body.input_value() == line + "\n\n" + original
    body.fill(original)
    page.fill("#intro", "预览用摘要 · " + a["platform"])
    click("preview")
    expect(page.locator("#livePreview")).to_contain_text("预览未保存的修改")
    expect(page.locator(".phone")).to_contain_text(page.input_value("#title"))
    if a["platform"] == "微信":
        expect(page.locator(".phone img")).to_have_count(1)
        expect(page.locator("#livePreview")).to_contain_text("预览用摘要")
    else:
        expect(page.locator(".slideStrip img")).to_have_count(len(data["assets"]))
    assert read("article/" + str(a["id"]))["article"]["title"] == a["title"]
    click("backPreview")
    expect(page.locator("#intro")).to_have_value("预览用摘要 · " + a["platform"])
    assert body.input_value() == original


def full_raw_snapshot(directory):
    with closing(sqlite3.connect((Path(directory) / "pulse.db").as_uri() + "?mode=ro", uri=True)) as c:
        rows = c.execute("SELECT id, url FROM raw_items").fetchall()
        assert len({u for _, u in rows}) == len(rows)
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
        return dict(rows)


def test_live(b, directory):
    errors = []
    ctx = b.new_context(
        viewport={"width": 1440, "height": 980},
        permissions=["clipboard-read", "clipboard-write"],
        accept_downloads=True,
    )
    page = ctx.new_page()
    page.set_default_timeout(10000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
    page.on(
        "requestfailed",
        lambda r: errors.append((r.url, r.failure)) if r.failure != "net::ERR_ABORTED" else None,
    )
    page.on("dialog", lambda d: d.accept())
    page.goto(URL)
    click = lambda code: page.locator(f'[data-do="{code}"]').first.click()
    assert not read()["articles"]
    click("run:今日工作流")
    wait_for_run("今日工作流")
    state = read()
    print("sources", [(s["name"], s["count"]) for s in state["sources"] if s["status"] == "正常"])
    assert sum(1 for s in state["sources"] if s["count"]) >= 5
    assert len(state["raw_items"]) >= 50 and state["ranked"] and state["research_notes"]
    assert len(state["visual_assets"]) >= 9
    first = full_raw_snapshot(directory)
    page.reload(wait_until="networkidle")
    page.screenshot(path=ART / "desktop.png")
    click("run:全网检索")
    wait_for_run("全网检索")
    state = read()
    urls = full_raw_snapshot(directory)
    assert first.items() <= urls.items()
    assert len(urls) - len(first) == read("collections")["items"][0]["summary"]["added"]
    assert len(state["raw_items"]) == min(600, len(urls))
    print("unique", len(first), len(urls), flush=True)
    page.reload(wait_until="networkidle")
    radar_checks(page, click, state)
    for i in range(14):
        click(f"go:{i}")
        expect(page.locator("nav .active")).to_have_attribute("data-do", f"go:{i}")
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), i
    notes = [n for n in state["research_notes"] if any(x.get("alignment") for x in n["evidence"])]
    assert notes
    n = max(notes, key=lambda one: sum(1 for x in one["evidence"] if x.get("alignment")))
    manifests = [x for x in n["evidence"] if x.get("alignment")]
    print(
        "edition manifests",
        [(r["owner"], r["expected"], r.get("version"), r["alignment"]) for r in manifests],
    )
    click("go:4")
    click("topic:" + str(n["topic"]))
    box = page.locator("dialog .versionEvidence")
    expect(box).to_contain_text("下游版本对照")
    for record in manifests:
        expect(box).to_contain_text(record["name"])
        expect(box).to_contain_text(record["status"])
    box.scroll_into_view_if_needed()
    page.screenshot(path=ART / "manifests.png")
    for width in (320, 360, 390):
        page.set_viewport_size({"width": width, "height": 844})
        box.scroll_into_view_if_needed()
        assert page.locator("dialog").evaluate("(d)=> d.scrollWidth<=d.clientWidth+1"), width
    page.screenshot(path=ART / "manifests-mobile.png")
    click("close")
    page.set_viewport_size({"width": 1440, "height": 980})
    click("go:0")
    click("topic:" + str(state["ranked"][0]["id"]))
    expect(page.locator("dialog")).to_contain_text("真实关注度")
    expect(page.locator("dialog")).to_contain_text("选题依据")
    expect(page.locator("dialog")).to_contain_text("用于选择科普角度")
    click("close")
    for name in ["微信", "小红书"]:
        a = next(a for a in state["articles"] if a["platform"] == name)
        aid = a["id"]
        data = read("article/" + str(aid))
        assert len(data["article"]["titles"]) == 5
        assert 800 <= len(a["body"]) <= 1600 if name == "微信" else 300 <= len(a["body"]) <= 700
        assert a["review"] and a["fact_check"] == "待核验"
        click("go:5" if name == "微信" else "go:6")
        click(f"edit:{aid}")
        assert data["generation"]["context"]["fact"] in a["body"]
        assert data["generation"]["method"] == "本地专题" and data["review"]["rev"] == 1
        page.locator("#originCard > summary").click()
        expect(page.locator("#originCard")).to_contain_text(data["generation"]["context"]["fact"])
        expect(page.locator("#originCard")).to_contain_text("未请求写作模型")
        expect(page.locator("#originCard")).to_contain_text("教学练习")
        if name == "微信":
            page.screenshot(path=ART / "writer.png")
        page.locator("#originCard > summary").click()
        if name == "微信":
            click("facts")
            page.screenshot(path=ART / "facts.png")
            click("factLocate:0")
            selected = page.locator("#body").evaluate("el=>el.value.slice(el.selectionStart,el.selectionEnd)")
            assert selected == data["generation"]["context"]["fact"]
        page.fill("#title", "浏览器保存 · " + name)
        edit_checks(page, click, data)
        click("rich")
        page.locator("#rich").click()
        page.keyboard.press("Control+End")
        page.keyboard.insert_text("编辑检查")
        click("rich")
        assert "编辑检查" in page.locator("#body").input_value()
        click("save")
        expect(page.locator("dialog>div>h2")).to_contain_text("v2")
        assert read("article/" + str(aid))["article"]["intro"] == "预览用摘要 · " + name
        for key in ["title", "body", "tags", "intro" if name == "微信" else "comment"]:
            click("copy:" + key)
            expect(page.locator("#toast")).to_have_text("已复制")
            assert page.evaluate("navigator.clipboard.readText()") == page.locator("#" + key).input_value()
        if name == "微信":
            click("copy:html")
            expect(page.locator("#toast")).to_contain_text("已复制图文排版")
            assert "text/html" in page.evaluate("async()=> (await navigator.clipboard.read())[0].types")
            clipboard_html = page.evaluate(
                "async()=>await (await (await navigator.clipboard.read())[0].getType('text/html')).text()"
            )
            assert "浏览器保存" in clipboard_html and "data:image/png" in clipboard_html
        for fmt in ("zip", "html"):
            with page.expect_download() as download:
                page.locator(f'dialog a[href*="/{fmt}?rev="]').click()
            path = download.value.path()
            if fmt == "zip":
                with zipfile.ZipFile(path) as pack:
                    pics = [p for p in pack.namelist() if p.endswith(".png")]
                    sizes = [Image.open(io.BytesIO(pack.read(p))).size for p in pics]
                    print(name, len(a["body"]), sizes)
                    external = [r for r in data["note"]["evidence"] if r.get("alignment")]
                    assert ("编辑参考-下游版本.txt" in pack.namelist()) == bool(external)
                    for ref in external:
                        assert ref["url"] in pack.read("编辑参考-下游版本.txt").decode()
                        assert ref["url"] not in pack.read("article.html").decode()
                        if name == "微信":
                            assert ref["url"] not in pack.read("正文.md").decode()
                    if name == "微信":
                        assert sizes == [(1350, 600), (1080, 920)]
                        assert "预览用摘要" in pack.read("摘要.txt").decode()
                        assert "浏览器保存" in pack.read("正文.md").decode()
                    else:
                        assert 5 <= len(pics) <= 8 and set(sizes) == {(1080, 1440)}
            else:
                assert "浏览器保存" in path.read_text(encoding="utf-8")
        click("image:" + str(data["assets"][0]["id"]))
        page.fill("#heading", "测试标题")
        click("redraw")
        expect(page.locator("dialog>div>h2")).to_contain_text("v3")
        assert read("article/" + str(aid))["assets"][0]["heading"] == "测试标题"
        if name == "小红书":
            tiles = page.locator("dialog [data-asset]")
            tiles.nth(1).drag_to(tiles.nth(2))
            expect(page.locator("dialog>div>h2")).to_contain_text("v4")
            assert read("article/" + str(aid))["assets"][2]["id"] == data["assets"][1]["id"]
        click("preview")
        expect(page.locator(".phone")).to_contain_text("浏览器保存")
        click("close")
    click("go:10")
    page.fill("#query", "编辑检查")
    click("search")
    expect(page.locator("main .artthumb")).to_have_count(2)
    click("go:13")
    expect(page.locator("#modelSection .modelrow")).to_have_count(4)
    expect(page.locator("#modelSection")).to_contain_text("今日 0 次模型请求")
    expect(page.locator("#writing_mode")).to_have_value("自动")
    page.locator("#writing_mode").select_option("本地专题")
    with page.expect_response("**/api/config"):
        click("config")
    assert read()["config"]["writing_mode"] == "本地专题"
    page.reload(wait_until="networkidle")
    click("go:13")
    expect(page.locator("#writing_mode")).to_have_value("本地专题")
    click("model:TEXT")
    expect(page.locator("dialog")).to_contain_text("未配置密钥")
    expect(page.locator('dialog [data-do="modelProbe:TEXT"]')).to_have_count(0)
    expect(page.locator('dialog [data-do="modelTrial:TEXT"]')).to_have_count(0)
    page.locator('dialog [data-do="modelHelp"]').click()
    expect(page.locator("dialog")).to_contain_text("PULSE_ENABLE_PAID")
    click("close")
    page.fill("#styleName", "标题偏好")
    page.fill("#styleText", "如何读懂模型？")
    click("style")
    expect(page.locator("main")).to_contain_text("问句数")
    expect(page.locator("#toast")).not_to_have_class("visible")
    page.set_viewport_size({"width": 390, "height": 844})
    for i in range(14):
        page.locator("#hamb").click()
        click(f"go:{i}")
        expect(page.locator("nav .active")).to_have_attribute("data-do", f"go:{i}")
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), ("mobile", i)
        if i == 0:
            page.wait_for_timeout(400)
            page.screenshot(path=ART / "mobile.png")
    assert not read()["publish_records"] and not read()["distribution_jobs"]
    page.locator("#hamb").click()
    click("go:8")
    page.locator(f'main [data-do="edit:{aid}"]').first.click()
    page.locator("#originCard > summary").click()
    expect(page.locator("#originCard")).to_contain_text("教学练习")
    assert page.locator("dialog").evaluate("(d)=> d.scrollWidth<=d.clientWidth+1")
    page.screenshot(path=ART / "writer-mobile.png")
    page.locator("#originCard > summary").click()
    page.locator("#body").evaluate("(b)=>{b.focus();b.setSelectionRange(0,0)}")
    click("rewrite")
    expect(page.locator("#suggestion")).to_be_visible()
    page.select_option("#rewriteMode", "补充练习")
    expect(page.locator("#suggestion")).to_have_value(re.compile("假设场景"))
    assert page.locator("dialog").evaluate("(d)=> d.scrollWidth<=d.clientWidth+1")
    page.screenshot(path=ART / "paragraph-mobile.png")
    click("discardProposal")
    click("preview")
    expect(page.locator(".slideStrip img")).to_have_count(7)
    page.screenshot(path=ART / "live-preview-mobile.png")
    page.keyboard.press("Escape")
    expect(page.locator("#livePreview")).to_have_count(0)
    click("facts")
    expect(page.locator("#factBoard")).to_contain_text("适用范围")
    click("factEdit:0")
    page.fill("#factReason", "测试记录 · 待核对版本")
    click("useRef:0")
    assert page.input_value("#factLink").startswith("https://")
    click("factMark:0:存疑")
    expect(page.locator("#fact-0")).to_contain_text("测试记录 · 待核对版本")
    click("decide:核验")
    expect(page.locator("#toast")).to_contain_text("项待核对")
    assert read("article/" + str(aid))["article"]["fact_check"] == "待核验"
    assert page.locator("dialog").evaluate("(d)=> d.scrollWidth<=d.clientWidth+1")
    page.screenshot(path=ART / "fact-mobile.png")
    click("factEdit:0")
    page.fill("#factReason", "测试记录 · 仅核对来源范围")
    click("factMark:0:已核对")
    expect(page.locator("#fact-0")).to_contain_text("仅核对来源范围")
    page.locator("#factHistory summary").click()
    expect(page.locator("#factHistory")).to_contain_text("待核对版本")
    click("decide:核验")
    expect(page.locator("dialog .reviewmeta .tag").filter(has_text="已核验")).to_be_visible()
    click("decide:通过")
    expect(page.locator("dialog")).to_contain_text("一键分发准备")
    click("decide:准备")
    expect(page.locator("dialog")).to_contain_text("待手动发布")
    assert len(read()["distribution_jobs"]) == 1 and not read()["publish_records"]
    assert not errors, errors
    ctx.close()
    return aid


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ART) as datadir:
        proc = start(datadir)
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(executable_path=shutil.which("chromium") or None)
                aid = test_live(b, datadir)
                b.close()
        finally:
            proc.terminate()
            proc.wait(25)
        proc = start(datadir)
        try:
            assert read("article/" + str(aid))["article"]["title"] == "浏览器保存 · 小红书"
            print("Browser, network, persistence PASS")
        finally:
            proc.terminate()
            proc.wait(25)
