"""Real public metadata and isolated drafts, embedded by a user-selected loopback-only service."""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

PROBES = {
    "智能体调用链": "如何顺着工具回执和助手的操作记录去排查问题",
    "智能体预算": "多次请求能不能先把要花的额度留出来",
    "模型路由": "给不同类型的问题选择适合的模型",
    "模型自检": "让模型挑出自己的幻觉是否可靠",
    "知识图谱": "怎么整理人和活动之间的关系",
    "会话状态换出": "之前的运行状态能否存到硬盘恢复",
    "上下文窗口": "一口气发整本书给助手，它会漏看中间的内容吗",
    "向量索引": "用不同的说法也能搜出同款商品吗",
    "模型量化": "模型压缩到更低的位数需要付出什么代价",
    "MCP 工具发现": "怎么让助手知道服务器提供了哪些可调用的功能",
    "最小权限": "只要读取数据，为什么还申请删除权限",
    "推理预算": "额外的思考步骤会消耗多少计算资源",
    "本地推理": "我的笔记本跑模型总是爆内存",
    "多模态输入": "助手把照片里的东西和问题联系起来靠什么",
    "检索增强生成": "公司资料喂给助手后怎么查它的引用依据",
    "接口限流": "调用次数超过配额，隔多久再请求比较好",
    "推理调度": "大量用户同时访问时怎样给问题排队",
    "结构化输出": "怎样限定模型只返回 JSON 指定字段",
    "低秩适配": "有办法只训练很少一部分参数，改变文本口吻吗",
    "语音识别": "录音生成的字幕经常把同音字搞混",
    "文档版面解析": "识字软件把左右两列文字连在一起了",
    "混合专家模型": "每次计算只用一部分网络是如何挑选的",
    "工作流": "接到客户留言后怎么自动分步骤处理",
    "工具调用": "编程助手是如何拿到测试程序运行结果的",
    "语音轮次判断": "语音助手应该等我把话讲完再开口",
    "多智能体协作": "不同角色的 AI 一起完成任务能交叉验证吗",
    "说话人分离": "会议录音里怎么区分发言的人",
    "命令行助手": "敲终端命令时能请机器人解释风险吗",
    "分词与词元": "汉字和模型处理的单位相同吗",
    "模型评测": "如何检查排行榜是否和自己的工作任务一致",
}


# A separate set of prompts kept out of glossary tuning. Labels express editorial intent.
VALIDATION = {
    "智能体调用链": "想把机器人干过的事按前后依赖串起来，怎么找出错的那一步",
    "智能体预算": "自动反复改稿时，怎样知道还够不够再运行一轮",
    "模型路由": "同一个聊天框每次都用同一个大脑回答问题吗",
    "模型自检": "让助手对它刚写的答案再挑一次错，还有可能瞎编吗",
    "知识图谱": "人物资料里两个人一起出席活动，就能推断是同事吗",
    "会话状态换出": "关了程序过一阵再打开，长对话是不是又要从头算起",
    "上下文窗口": "聊天太久，再问开头提到的人名就不准了，为什么",
    "向量索引": "我有几千张家具介绍，怎么筛出风格最像的一批",
    "模型量化": "参数保存的小数位少了会影响输出质量吗",
    "MCP 工具发现": "有通用办法让不同的助手都接入同一套查票服务吗",
    "最小权限": "能不能给程序划个范围，只让它碰指定的几个文件",
    "推理预算": "回答数学题时，调高模型的脑力档位有什么用",
    "本地推理": "在自己的电脑里运行聊天机器人需要多大的显存",
    "多模态输入": "发了张超市收据，它是怎样看明白小票的",
    "检索增强生成": "客服答复政策前，能否先从公司文档里查几段参考",
    "接口限流": "我请求服务的速度太快，服务器拒绝我了",
    "推理调度": "怎么让一块显卡同时服务更多提问的人",
    "结构化输出": "怎么保证拿到的回答可以直接让程序按指定的格式读取",
    "低秩适配": "不改原有模型，如何单独保存一套训练出的风格",
    "语音识别": "视频里的方言怎么变成准确的文字稿",
    "文档版面解析": "书页上的左右两栏内容，电脑读的时候总是错位",
    "混合专家模型": "神经网络很大，每轮只启用小部分怎么做到的",
    "工作流": "收集报名表后自动查重再发通知，如何设计步骤",
    "工具调用": "助手声称已经建好日程，怎样确定它真的做了这件事",
    "语音轮次判断": "通话时我还没说完，机器人就接着往下说",
    "多智能体协作": "让几个机器人扮演不同的编辑，相互检查会更靠谱吗",
    "说话人分离": "录音怎么按每个人说的话分段",
    "命令行助手": "在黑色窗口里敲指令，有办法先判断危险吗",
    "分词与词元": "语言模型是按一个个汉字读取吗",
    "模型评测": "模型考了高分，怎么判断它能胜任实际工作",
}


def prepare():
    root = Path(__file__).resolve().parents[1]
    data = Path(os.environ["PULSE_DATA"]).resolve()
    assert data.is_relative_to(root / "test-results") and data.name.startswith("tmp")
    assert not (data / "pulse.db").exists()
    sys.path.insert(0, str(root))
    import collector
    import db as d
    import editorial as ed

    assert d.engine.dialect.name == "sqlite" and d.DATA == data
    assert not os.getenv("PULSE_ENABLE_PAID") and not os.getenv("PULSE_ENABLE_LOCAL")
    d.init()
    print(collector.collect(force=True), flush=True)
    print(ed.analyze(), flush=True)
    with d.engine.begin() as c:
        d.put(
            c,
            d.settings,
            dict(name="config"),
            value=d.config(c) | dict(mode="手动", limits=[20, 20, 20, 10, 10], tokens=50000),
        )
        ranked = ed.ranked(c)
    if len(ranked) < 5:
        raise RuntimeError("可用真实选题不足，未生成测试稿")
    for i, topic in enumerate(ranked):
        ed.research(topic["id"])
        ed.write(topic["id"], "微信" if i % 2 == 0 else "小红书")
    with d.engine.connect() as c:
        assert not d.one(c, d.usage) and not d.one(c, d.distribution) and not d.one(c, d.published)


def check(browser, url, read, art):
    from playwright.sync_api import expect

    page = browser.new_page(viewport={"width": 1320, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("dialog", lambda d: d.accept())
    page.goto(url)

    def click(code):
        page.locator(f'[data-do="{code}"]').first.click()

    click("go:10")
    expect(page.locator("#indexPanel")).to_contain_text("本机")
    data = read("semantic/status")
    assert data["ready"] and data["local"] and not data["indexed"]
    print("model", data["model"], "total", data["total"])
    inventory = read("library")
    assert inventory["total"] == data["total"]
    concepts = {a["concept"] for a in inventory["matches"]}
    page.fill("#query", "之前有没有讲过MoE？")
    click("semantic")
    expect(page.locator("#historyResults")).to_contain_text("范围内没有可用索引")
    assert not read()["model_usage"]
    click("libraryReset")
    expect(page.locator("#query")).to_have_value("")
    page.locator(".modelExcerpts summary").click()
    expect(page.locator(".modelExcerpts p")).to_have_count(data["batch"])
    page.locator(".modelExcerpts summary").click()
    while data["batch"]:
        count = data["indexed"] + data["batch"]
        click("indexBatch")
        expect(page.locator("#indexPanel")).to_contain_text(f"{count} / {data['total']} 篇", timeout=60000)
        data = read("semantic/status")
        print(data["job"])
        assert data["indexed"] == count and data["job"]["status"] == "完成"
    assert data["indexed"] == data["total"] == len(read()["model_usage"])
    first = next((q for k, q in PROBES.items() if k in concepts), "怎么理解智能助手")
    page.fill("#query", first)
    click("semantic")
    expect(page.locator("#historyResults")).to_contain_text("余弦相似度")
    page.screenshot(path=art / "library-live.png")
    page.set_viewport_size({"width": 390, "height": 844})
    page.select_option("#historyPlatform", "微信")
    page.fill("#query", "拥有多大内存才够")
    page.uncheck("#glossaryHints")
    with page.expect_response("**/api/semantic") as record:
        click("semantic")
    assert {r["platform"] for r in record.value.json()["matches"]} == {"微信"}
    assert not record.value.json()["enrich"]
    expect(page.locator("#historyResults")).to_contain_text("余弦相似度")
    assert page.locator("body").evaluate("e=>e.scrollWidth<=innerWidth+1")
    page.screenshot(path=art / "library-mobile.png")
    calls = 0
    for name, probes in (("dev", PROBES), ("held-out", VALIDATION)):
        for enrich in (False, True):
            top = three = total = 0
            for concept, q in probes.items():
                if concept not in concepts:
                    continue
                response = page.request.post(
                    url + "/api/semantic", data={"q": q, "enrich": enrich}, headers={"X-Pulse": "1"}
                )
                calls += 1
                assert response.ok
                payload = response.json()
                assert payload["semantic"] and payload["compared"] == data["total"]
                ordered = [v["similarity"] + v["bonus"] for v in payload["matches"]]
                assert all(a + 0.00011 >= b for a, b in zip(ordered, ordered[1:], strict=False))
                ranked = [v["concept"] for v in payload["matches"]]
                place = ranked.index(concept) + 1 if concept in ranked else 0
                if place != 1:
                    print(concept, place, ranked[:3])
                total += 1
                top += place == 1
                three += 0 < place <= 3
            print("observed", name, "enrich", enrich, {"probes": total, "first": top, "top3": three})
    state = read()
    usage = state["model_status"]["usage"]
    assert usage["requests"] == data["total"] + 2 + calls and not usage["failures"] and usage["cost"] == 0
    assert not state["publish_records"] and not state["distribution_jobs"]
    assert not errors, errors
    print("local calls", usage)
    page.close()


def run(args):
    from browser import ART, PY, ROOT, URL, environment, read
    from playwright.sync_api import sync_playwright

    server = urlsplit(args.url)
    if (
        server.hostname not in ("127.0.0.1", "localhost")
        or not server.port
        or server.scheme != "http"
        or server.username
        or server.password
        or server.query
        or server.fragment
    ):
        raise ValueError("只允许使用无凭证的回环地址")
    with tempfile.TemporaryDirectory(dir=ART) as tmp:
        env = environment(tmp)
        subprocess.run([PY, "-u", "tests/local_embeddings.py", "--prepare"], cwd=ROOT, env=env, check=True)
        env.update(
            PULSE_ENABLE_LOCAL="1", EMBED_MODEL=args.model, EMBED_PROVIDER="local", EMBED_BASE_URL=args.url
        )
        for phase in (1, 2):
            proc = subprocess.Popen([PY, "main.py"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL)
            try:
                for _ in range(90):
                    try:
                        state = read("semantic/status")
                        break
                    except OSError:
                        time.sleep(0.25)
                else:
                    raise RuntimeError("浏览器服务启动失败")
                if phase == 1:
                    with sync_playwright() as pw:
                        b = pw.chromium.launch(executable_path=shutil.which("chromium") or None)
                        check(b, URL, read, ART)
                        b.close()
                else:
                    assert state["indexed"] == state["total"] > 0 and not state["batch"]
                    print("PASS persisted", state["indexed"])
            finally:
                proc.terminate()
                proc.wait(30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--model", default="bge-small-zh-v1.5")
    parser.add_argument("--url", default="http://127.0.0.1:18787/v1")
    args = parser.parse_args()
    prepare() if args.prepare else run(args)
