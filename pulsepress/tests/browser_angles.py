"""Exercise two draft platforms against freshly collected, public multi-angle material."""

import shutil
import tempfile
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from browser import ART, URL, read, start
from playwright.sync_api import expect, sync_playwright


def exercise(browser, tmp, processes):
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

    def save(key):
        with p.expect_response(f"**/api/topic/{tid}/angle") as result:
            click(f"setAngle:{tid}:" + key)
        assert result.value.json()["changed"]
        expect(p.locator("#angles .sectionhead")).to_contain_text("已手选" if key else "自动推荐")

    def filter_by(value):
        with p.expect_response(
            lambda r: "/api/radar?" in r.url and parse_qs(urlsplit(r.url).query).get("angle") == [value]
        ) as response:
            p.select_option("#angleFilter", value)
        data = response.value.json()
        expect(p.locator("#results")).to_contain_text(f"{data['total']} 个事件")
        return data

    try:
        run("run:全网检索")
        assert not read()["articles"]
        click("go:1")
        data = filter_by("多个角度")
        assert data["total"] > 0, "此次来源没有多角度事件"
        tid = data["items"][0]["topic"]
        print(data["total"], "multi-angle events, first topic", tid)
        click("topic:" + str(tid))
        path = "topic/" + str(tid)
        original = read(path)
        options = original["angles"]["options"]
        next_angle = next(o for o in options if not o["active"])
        key = next_angle["key"]
        assert len(options) >= 2 and next_angle["anchor"] in next_angle["quote"]
        p.locator("#angles").scroll_into_view_if_needed()
        p.screenshot(path=ART / "angles.png")
        save(key)
        first = read(path)
        assert first["card"]["concept"] == next_angle["concept"]
        assert first["topic"]["angle"] == next_angle["wx"]
        save("")
        assert original["topic"]["angle"] == read(path)["topic"]["angle"]
        for w in (320, 390):
            p.set_viewport_size(dict(width=w, height=844))
            assert p.locator("dialog").evaluate("e=>e.scrollWidth<=e.clientWidth")
        save(key)
        expect(p.locator("#angles .isActive")).to_contain_text(next_angle["concept"])
        p.locator("#angles").evaluate("e=>e.scrollIntoView({block:'start'})")
        p.screenshot(path=ART / "angles-mobile.png")
        click("close")
        p.set_viewport_size(dict(width=1420, height=1000))
        assert filter_by("已手选")["total"] == 1
        click("go:2")
        run("run:分析")
        expect(p.locator("dialog")).not_to_be_visible()
        # Leave the old workspace before deliberately taking its server offline.
        p.goto("about:blank")
        processes[-1].terminate()
        processes[-1].wait(timeout=20)
        processes.append(start(tmp))
        p.goto(URL)
        click("go:1")
        assert filter_by("已手选")["total"] == 1
        assert read(path)["angles"]["pinned"] and len(read(path)["angles"]["log"]) == 3
        click(f"topic:{tid}")
        expect(p.locator("#angles .isActive")).to_contain_text(next_angle["concept"])
        run(f"write:{tid}:微信")
        click("go:1")
        p.fill("#query", original["event"]["title"][:30])
        click("search")
        click("topic:" + str(tid))
        expect(p.locator("#angles")).to_contain_text("已有稿件")
        expect(p.locator('#angles [data-do^="setAngle:"]')).to_have_count(0)
        run(f"write:{tid}:小红书")
        final = read()
        assert not final["distribution_jobs"] and not final["publish_records"]
        assert read("models")["usage"]["requests"] == 0
        assert len(final["articles"]) == 2
        for article in final["articles"]:
            aid = article["id"]
            detail = read(f"article/{aid}")
            angle = detail["generation"]["context"]
            assert angle["selected_angle"]["anchor"] == next_angle["anchor"]
            assert angle["signal"]["key"] == key and angle["fact"] in article["body"]
            assert angle["signal"]["concept"] == next_angle["concept"]
            assert len(detail["assets"]) == (2 if article["platform"] == "微信" else 7)
            print(article["platform"], article["title"], len(article["body"]), len(detail["assets"]))
        assert not read("radar?" + urlencode({"angle": "已手选"}))["total"]
        assert not errors, errors
        print("Live angles, restart, two drafts, no distribution PASS")
    except Exception:
        p.screenshot(path=ART / "angles-error.png")
        print("browser errors", errors[:4])
        raise
    finally:
        ctx.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ART) as tmp, sync_playwright() as pw:
        servers = [start(tmp)]
        try:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium") or None)
            exercise(browser, tmp, servers)
            browser.close()
        finally:
            servers[-1].terminate()
            servers[-1].wait(timeout=20)
