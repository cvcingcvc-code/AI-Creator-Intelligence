"""Live Chromium project/model comparison. Only local writes and unauthenticated reads."""

import shutil
import subprocess
import tempfile
import zipfile
from urllib.parse import parse_qs, urlsplit

from browser import ART, PY, ROOT, URL, environment, read, start, wait_for_run
from playwright.sync_api import expect, sync_playwright


def seed(tmp):
    subprocess.run(
        [
            PY,
            "-c",
            """import db as d
from model_mentions import SOURCES
d.init()
with d.engine.begin() as c:
    c.execute(d.sources.update().values(enabled=d.sources.c.name.in_(list(SOURCES))))
    d.put(c,d.settings,dict(name="config"),value=dict(paused=True))""",
        ],
        cwd=ROOT,
        env=environment(tmp),
        check=True,
    )


def exercise(b):
    ctx = b.new_context(viewport=dict(width=1430, height=998), accept_downloads=True)
    p = ctx.new_page()
    errors = []
    p.set_default_timeout(15000)
    p.on("pageerror", lambda err: errors.append(str(err)))
    p.on("console", lambda err: errors.append(err.text) if err.type == "error" else None)
    p.on("response", lambda r: errors.append((r.status, r.url)) if r.status >= 400 else None)
    p.on("requestfailed", lambda r: errors.append(r.failure) if r.failure != "net::ERR_ABORTED" else None)
    p.goto(URL)

    def click(code):
        p.locator(f'[data-do="{code}"]').first.click()

    try:
        click("run:全网检索")
        wait_for_run("全网检索")
        p.reload(wait_until="networkidle")
        click("go:1")
        with p.expect_response(
            lambda r: (
                "/api/radar?" in r.url and parse_qs(urlsplit(r.url).query).get("evidence") == ["型号对读"]
            )
        ) as result:
            p.select_option("#signal", "型号对读")
        feed = result.value.json()
        assert feed["total"] > 0, "样本缺少不同项目的同型号材料"
        expect(p.locator("#results")).to_contain_text(f"{feed['total']} 个事件")
        article = max(feed["items"], key=lambda r: r["score"])
        tid = article["topic"]
        print(feed["total"], "eligible", tid, article["name"] if "name" in article else article["source"])
        click(f"topic:{tid}")
        expect(p.locator(".modelMentions")).to_contain_text("待回读")
        click(f"research:{tid}")
        wait_for_run("指定研究")
        fresh = read(f"topic/{tid}")
        rows = fresh["note"]["evidence"][0]["comparisons"]
        hit = next(r for r in rows if r["matched"])
        other = hit["other"]
        assert hit["lead"]["owner"] != other["owner"]
        assert other["owner"] not in fresh["event"]["analysis"]["coverage"]["owners"]
        print("checked", hit["label"], hit["lead"]["name"], other["name"], hit["reason"])
        click(f"topic:{tid}")
        expect(p.locator(".modelMentions")).to_contain_text("均有提及")
        expect(p.locator(".modelMentions")).to_contain_text(other["term"])
        p.locator(".modelMentions").scroll_into_view_if_needed()
        p.screenshot(path=ART / "model-evidence.png")
        click(f"write:{tid}:微信")
        wait_for_run("指定创作")
        p.reload(wait_until="networkidle")
        state = read()
        assert len(state["articles"]) == 1 and not state["distribution_jobs"]
        aid = state["articles"][0]["id"]
        detail = read(f"article/{aid}")
        assert detail["facts"]["source"]["comparisons"] == rows
        assert other["url"] not in detail["html"]
        click("go:8")
        click("edit:" + str(aid))
        click("facts")
        expect(p.locator("#factBoard .modelMentions")).to_contain_text(other["term"])
        for width in (320, 390):
            p.set_viewport_size(dict(width=width, height=844))
            assert p.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
        p.locator(".modelMentions").evaluate("e=>e.scrollIntoView({block:'start'})")
        p.screenshot(path=ART / "model-evidence-mobile.png")
        with p.expect_download() as download:
            p.locator('dialog a[href*="/zip?"]').first.click()
        with zipfile.ZipFile(download.value.path()) as z:
            assert other["url"] in z.read("编辑参考-型号对读.txt").decode()
            for name in ("article.html", "正文.md", "文案.txt"):
                assert other["url"] not in z.read(name).decode()
        assert not errors, errors
        print("Desktop, mobile, snapshot and editorial-only ZIP PASS")
    except Exception:
        print("browser errors", errors[:3])
        p.screenshot(path=ART / "model-evidence-error.png")
        raise
    finally:
        ctx.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ART) as tmp, sync_playwright() as pw:
        seed(tmp)
        proc = start(tmp)
        try:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium") or None)
            exercise(browser)
            browser.close()
        finally:
            proc.terminate()
            proc.wait(timeout=20)
