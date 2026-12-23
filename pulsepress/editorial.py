"""Evidence, selection, local explainers and independent rule review."""

import math
import re
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher

import db as d
import insights
import models
from collector import PROJECTS, get_bytes

# Each teaching example is separate from the event. No model capabilities inferred from a release.
LESSONS = {
    "Claude Code": (
        "为什么 AI 读完一大堆文件，还是会改错地方？",
        "上下文窗口",
        "挑出相关文件|拼入有限上下文|生成修改建议",
        "模型每次生成回答时，只能利用这一次输入里能看到的信息。工具可以帮它找文件，但找到的内容还要经过筛选，才能放进有长度限制的上下文。窗口再大，也不保证每个细节都能被同样准确地利用。",
        "让助手把网店的退货期限改为七天。旧活动页写着三天，新规则藏在另一份文档里。先让它列出依据的文件和生效日期，再要求只改指定页面。",
        "容易把旧版规则当成现行规则",
        "生效日期和修改范围",
    ),
    "OpenAI Codex": (
        "AI 写完代码，为什么还要跑一遍测试？",
        "工具调用",
        "描述需求|执行受限工具|用结果校验",
        "语言模型根据输入提出下一步操作，真正打开文件、执行测试的是外部程序。程序把退出状态和输出交回模型，模型才有机会据此调整。每次执行都应该受权限和次数约束。",
        "让助手给记账表加一个退款统计。先给它一笔一百元的订单和一笔二十元的退款，要求最后净额为八十元，再加一笔重复退款作为反例。",
        "通过已有测试也可能漏掉没写进测试的情况",
        "净额、重复项和异常输入",
    ),
    "Ollama": (
        "把 AI 搬到电脑里，为什么内存总是不够？",
        "本地推理",
        "载入模型权重|处理对话片段|逐步生成回答",
        "运行语言模型，需要存放一组用来计算的参数，也要为对话过程中的中间结果留空间。生成下一个词元时，可以复用部分计算结果，减少重复计算。这些缓存也会占用内存，具体大小取决于模型和推理配置。",
        "用同一个本地模型整理会议纪要。先给它一段简短议程，再逐步加入不含隐私的模拟发言，观察系统的内存占用和首字出现时间。",
        "本地运行也要检查插件和外部请求是否传出了内容",
        "内存峰值、等待时间和遗漏项",
    ),
    "vLLM": (
        "同一个模型，为什么一到高峰就变慢？",
        "推理调度",
        "请求进入队列|动态组成批次|分步返回结果",
        "生成文字通常需要一轮轮计算。推理服务能把不同请求的计算合在一起，已经结束的请求可以让出位置给新请求。批量处理有助于提高吞吐量，但排队和显存限制仍会影响个人的等待时间。",
        "假设门店用一个助手回复尺码咨询。分别记录只有一个问题和同时进来多条问题时，首字出现和整段回复完成的时间。",
        "整体每秒处理更多文字，单个请求仍可能等得更久",
        "首字延迟和完成时间",
    ),
    "Transformers": (
        "同一句话，为什么不同 AI 算出来的字数不一样？",
        "分词与词元",
        "输入一句话|切成词元|映射为编号",
        "很多模型会先把文字拆成词元，再把词元映射成编号。分词器的词表和切分规则不同，一个词可能被整个保留，也可能拆成好几段。计费时常看到的 token，和你在编辑器里看到的字符数并不一一对应。",
        "把一段商品介绍分别写成中文、英文和混合编号的版本，用对应模型的分词器查看切分，保留原始文本和词元数。",
        "直接按字数估算调用成本可能偏离实际",
        "词元数量、原文含义和价格单位",
    ),
    "Gemini CLI": (
        "AI 为什么能在电脑上执行命令？",
        "命令行助手",
        "理解目标|确认命令权限|检查执行输出",
        "模型输出一段结构化的操作建议，命令行客户端负责解释它。客户端按授权范围调用系统工具，收集结果，再把必要的信息交回给模型。能做什么取决于客户端开放的工具和进程本身的权限。",
        "要把一批活动照片按日期归档，可以先在独立的临时目录放几个空文件，要求助手只列出拟改名清单，先检查同名冲突。",
        "错误命令可能覆盖原文件，陌生文件也可能夹带诱导指令",
        "目标路径、重名冲突和可撤销性",
    ),
    "OpenAI Python": (
        "接入 AI 时，为什么有时要排队重试？",
        "接口限流",
        "发送请求|检查响应状态|按限制重试",
        "服务端可以在一段时间里限制请求次数或词元用量。客户端收到限流响应时，应先读取服务给出的等待提示，再决定要不要延迟重试。设定上限能避免大量请求在同一时刻反复挤进来。",
        "要给一批商品生成短标题，可以先在测试程序里模拟一次限流响应，观察队列是否会等待、能否从上次完成的位置接着处理。",
        "没有去重保护的重试，可能把同一笔任务重复执行",
        "已完成条数、重试次数和唯一编号",
    ),
    "LangChain": (
        "为什么给 AI 接了资料库，它还是会答错？",
        "检索增强生成",
        "拆分资料|检索相关片段|带着证据回答",
        "检索器先根据问题找出可能相关的文本片段，再把这些片段和问题一起交给模型。检索环节会丢信息，生成环节也可能误读信息。分别看它找到了什么、又怎样解释，才能定位错误。",
        "准备两份不同年份的报销制度，问助手今年出差能报多少。要求它先列出找到的条款，再标注年份，最后才给出结论。",
        "相似度很高的段落也可能已经失效",
        "引用条款、适用年份和金额",
    ),
    "Dify": (
        "让 AI 按流程办事，哪一步最容易出错？",
        "工作流",
        "整理输入|按规则分支|人工确认",
        "工作流把一个目标拆成多个节点，每个节点接收上一步的输出。确定的判断可以用条件分支处理，含义模糊的文本交给模型，再用格式检查拦住缺失字段。",
        "试着把客户留言分成售后和咨询两组。加上一条同时提到购买和退款的留言，要求系统把冲突项转给人工。",
        "前一步分类错了，后续的步骤可能沿着错误分支继续执行",
        "冲突样本和人工接管条件",
    ),
    "AutoGen": (
        "多叫几个 AI 一起干活，结果就更可靠吗？",
        "多智能体协作",
        "拆分职责|交换证据|独立复核",
        "不同角色可以接收不同指令、资料和工具。一个负责找证据，一个写初稿，另一个按标准检查。角色之间传递的是消息，多个角色也可能引用同一个错误来源。",
        "准备一份产品说明，分别让两个角色提取售后条款和核对引文，故意放进一条没有出处的承诺，观察它能否被标出。",
        "角色数量不能替代独立证据",
        "来源是否独立和无依据的承诺",
    ),
}
GENERAL = (
    "怎么看懂一条 AI 新闻里的技术承诺？",
    "证据核对",
    "找到原文|拆解条件|设计对照",
    "一次演示通常只覆盖特定输入。把宣传语拆成任务、输入、输出和评价标准，才能判断结果是否能迁移到自己的场景。",
    "选一段公开产品介绍，要求工具提取规格，再手动核对是否遗漏单位、添加原文没有的数字。",
    "演示成功不能直接推导出所有场景都有效",
    "原文、数字和缺失项",
)
LABELS = ["时效性", "来源可信度", "真实关注度", "知识增量", "实用价值", "定位匹配", "视觉潜力", "差异化"]


def analyze():
    with d.engine.begin() as c:
        sources = {s["id"]: s for s in d.rows(c, d.sources)}
        follows = [k["word"] for k in d.rows(c, d.keywords) if k["kind"] != "黑名单"]
        cfg = d.config(c)
        ratings = defaultdict(list)
        for record in d.rows(c, d.feedback, d.feedback.c.rating.is_not(None)):
            article = d.one(c, d.articles, id=record["article"])
            prior = d.one(c, d.topics, id=article["topic"])
            source = d.one(c, d.events, id=prior["event"])["analysis"]["source"]
            ratings[source].append(record["rating"])
        items = defaultdict(list)
        for r in d.rows(c, d.raw, order=d.raw.c.id):
            items[r["event"]].append(r)
        for e in d.rows(c, d.events):
            refs = items[e["id"]]
            r = refs[0]
            src = sources[r["source"]]
            title, concept, steps, detail, case, risk, check = insights.lesson(
                src["name"], r["summary"], LESSONS, GENERAL
            )
            if src["name"] not in LESSONS:
                title = e["title"][:28] + "，该如何验证？"
            text = e["title"] + " " + r["summary"]
            matched = [k for k in follows if k.lower() in text.lower()]
            heat = r["heat"]
            evidence = (
                "数据不足"
                if heat is None
                else f"{heat} " + ("HN 积分" if src["kind"] == "hn" else "GitHub reactions（仅该版本）")
            )
            age = (
                (datetime.now(d.TZ) - datetime.fromisoformat(r["published"])).total_seconds() / 86400
                if r["published"]
                else None
            )
            detailed = len(r["summary"]) >= 100
            recent = age is not None and 0 <= age <= 45
            is_beta = bool(re.search("alpha|nightly|preview|beta", e["title"], re.I))
            familiar = src["name"] in LESSONS
            written = d.one(c, d.articles, topic=(d.one(c, d.topics, event=e["id"]) or {}).get("id"))
            a = dict(
                event=e["title"],
                source=src["name"],
                attribution="项目发布说明" if familiar else "来源报道",
                attention=evidence,
                sentiment="评论样本不足，无法判断支持或反对",
                controversy="暂无可验证争议",
                reasoning="编辑推断 · " + risk,
                impact=case,
                field="、".join(e["tags"]),
                technology=concept,
                steps=steps,
                check=check,
                matched=matched,
                suitable=detailed and recent and not is_beta,
                platform="公众号讲原理，小红书做步骤拆解" if detailed else "缺少细节，建议补充原文",
            )
            d.edit(c, d.events, e["id"], analysis=a)
            prev_topic = d.one(c, d.topics, event=e["id"])
            if prev_topic and written:
                title = prev_topic["angle"]
                # Preserve the original teaching material after a draft was created.
                old_card = d.one(c, d.cards, topic=prev_topic["id"])
                if old_card:
                    concept, detail, case, risk = (
                        old_card[f] for f in ("concept", "explanation", "sample", "caution")
                    )
            votes = ratings[src["name"]]
            fit = 1 if matched else 0.8 if familiar else 0.5
            reason = "命中 " + "、".join(matched) if matched else concept
            if len(votes) >= 3:
                fit = 0.75 * fit + 0.25 * sum(votes) / (5 * len(votes))
                reason += f" · {len(votes)} 次同源人工评分参与匹配"
            parts = [
                (
                    max(0, 1 - age / 15) if age is not None and age >= 0 else 0,
                    r["published"] or "缺少发布时间",
                ),
                (r["trust"] / 15, src["name"] + " · " + a["attribution"]),
                (min(1, math.log1p(max(0, heat or 0)) / math.log(51)), evidence),
                (1 if detailed else 0.2, f"摘要 {len(r['summary'])} 字符，信息量代理指标"),
                (0.9 if familiar and detailed else 0.4, case),
                (fit, reason),
                (0.9 if familiar else 0.5, steps),
                (
                    0 if written else 0.5 if e["parent"] else 1,
                    "已创作" if written else "系列更新" if e["parent"] else "首次入库",
                ),
            ]
            breakdown = [
                dict(label=l, score=round(m * f), max=m, reason=reason)
                for l, m, (f, reason) in zip(LABELS, cfg["weights"], parts, strict=True)
            ]
            total = sum(p["score"] for p in breakdown)
            tid = d.put(
                c,
                d.topics,
                dict(event=e["id"]),
                angle=title,
                score=total,
                stage="已创作" if written else "待研究",
            )
            prev = d.rows(c, d.scores, d.scores.c.topic == tid, d.scores.c.id.desc(), 1)
            if not prev or prev[0]["parts"] != breakdown:
                d.add(c, d.scores, topic=tid, parts=breakdown, total=total)
            d.put(c, d.cards, dict(topic=tid), concept=concept, explanation=detail, sample=case, caution=risk)
        families = defaultdict(list)
        for event in d.rows(c, d.events, order=d.events.c.updated):
            if event["analysis"]["source"] in PROJECTS:
                families[event["analysis"]["source"]].append(event)
        for group in families.values():
            parent = None
            for e in group:
                if e["parent"] != parent:
                    d.edit(c, d.events, e["id"], parent=parent)
                parent = e["id"]
        return f"已分析 {len(items)} 个事件，按 8 项依据评分"


def ranked(c):
    cfg = d.config(c)
    events = {e["id"]: e for e in d.rows(c, d.events)}
    output = []
    seen = set()
    for t in d.rows(c, d.topics, order=d.topics.c.score.desc()):
        e = events[t["event"]]
        a = e["analysis"]
        if t["score"] < cfg["minimum"] or not a["suitable"] or t["angle"] in seen:
            continue
        if cfg["language"] != "全部" and bool(
            re.search("[\u4e00-\u9fff]", e["title"].replace(" 发布 ", ""))
        ) != (cfg["language"] == "中文"):
            continue
        if cfg["region"] != "全球" and (a["source"] in ["IT之家", "量子位", "机器之心"]) != (
            cfg["region"] == "国内"
        ):
            continue
        seen.add(t["angle"])
        output.append(t)
    return output[: cfg["limits"][0]]


def research(tid):
    with d.engine.connect() as c:
        t = d.one(c, d.topics, id=tid)
        event = d.one(c, d.events, id=t["event"])
        refs = d.rows(c, d.raw, d.raw.c.event == event["id"])
        names = {s["id"]: s["name"] for s in d.rows(c, d.sources)}
    evidence = []
    for r in refs[:6]:
        src = names[r["source"]]
        status = "未核对原文"
        if src in PROJECTS and r["url"].startswith("https://github.com/" + PROJECTS[src] + "/releases/tag/"):
            try:
                page = get_bytes(r["url"]).decode(errors="replace")
                tag = r["title"].split(" 发布 ")[-1]
                status = (
                    "发布页与 API 版本一致（同源）" if tag in page and "<title>" in page else "未匹配到版本"
                )
            except Exception:
                status = "原始发布页不可达"
        evidence.append(
            dict(name=src, url=r["url"], published=r["published"], excerpt=r["summary"], status=status)
        )
    package = insights.registry(evidence[0]["name"], event["title"])
    if package:
        evidence.append(package)
    findings = {
        "来源陈述": event["title"],
        "独立核验": f"{len(set(v['name'] for v in evidence))} 个来源，仍需人工核对具体说法",
        "待核问题": "版本、实验条件与适用范围是否一致？",
        "编辑建议": event["analysis"]["impact"],
    }
    with d.engine.begin() as c:
        d.put(
            c,
            d.notes,
            dict(topic=tid),
            evidence=evidence,
            status="待人工核验",
            findings=findings,
            updated=d.now(),
        )
        if t["stage"] != "已创作":
            d.edit(c, d.topics, tid, stage="已研究")
    return f"研究 #{tid} · {evidence[0]['status']}"


def compose(e, k, n, platform):
    a = e["analysis"]
    s = a["source"]
    q, concept, steps, why, case, risk, check = insights.lesson(
        s, n["evidence"][0]["excerpt"], LESSONS, GENERAL
    )
    if s not in LESSONS:
        q = e["title"][:28] + "，该如何验证？"
    ref = n["evidence"][0]
    intro = f"借{e['title']}这条消息，聊聊{concept}。"
    fact = f"{(ref['published'] or '')[:10]}，{s} 的公开资料中有这样一条记录：{e['title']}。"
    excerpt = re.sub(r"[<>\[\]`#*]", "", ref["excerpt"][:106]) + "…"
    titles = [
        q,
        f"用一个小实验看懂{concept}",
        f"{s} 更新之后，聊聊{concept}",
        f"{concept}到底怎么工作？",
        f"用好 {s}，先看懂这三个步骤",
    ]
    special = insights.tutorial(concept, fact, excerpt, why, steps, case, risk, check)
    if platform == "微信" and special:
        body = special
    elif platform == "微信" and concept == "本地推理":
        body = f"""下载页上写着模型文件只有几 GB，为什么装好后，电脑还是卡得连切个窗口都费劲？

{fact}发布说明里有这样一段：

> {excerpt}

版本更新能告诉我们项目在做什么。要判断自己的机器能不能带得动，我们还得看运行时的内存账单。

## 模型文件只是第一笔开销

{why}

可以想象你要在餐桌上拼一盒拼图。盒子放得下，拆出来的拼片、已经拼好的部分，还有用来对照的说明书，也得有地方放。这个比喻只能说明“工作空间也要占地方”。实际计算时，处理器不会像人一样看图猜位置。

## 一句话发出去，电脑在忙什么？

**{steps.replace("|", " → ")}**

先是权重。你可以把它理解成训练结束后留下的一组数。模型要靠这些数进行计算。一个数用多少位来存、哪些层放到显卡里，都会影响运行时的内存分布。

接着是你发过去的材料。常见的 Transformer 模型会在计算注意力时保留一些中间结果，下次生成就不用从第一句话开始全部重算。这份记录常被叫作 KV 缓存。它和聊天软件里能翻出来的文字记录是两件事。删掉屏幕上的几行字，也不能保证运行时已经释放了对应的空间。

最后，程序本身还需要临时缓冲区。不同实现有的提前预留空间，有的按需申请，因此任务管理器里的曲线未必跟着每句话往上涨。

## 先别急着升级硬件

{case}

建议用三列做笔记：{check}。记下模型名称、量化版本和上下文设置，每轮都从空白对话开始，保持其他条件一致。系统内存和独立显卡的显存要分开看，使用统一内存的设备又是另一种情况。

如果短文本处理顺利，长文本明显变慢，可以先缩短输入，再比较分段整理和一次性处理有没有遗漏结论。若刚载入模型就吃紧，可以考虑更小的模型。换成更低精度的版本也可能节省空间，但要用你的任务重新检查质量。

## 哪些内容值得留在本地？

我的判断顺序是，先看材料是否允许交给这个工具，再看结果够不够准，最后才比较速度。{risk}。拿公开的练习材料起步，把权限和网络设置看清楚，才能放心换成自己的工作流程。

如果只能留一个离线 AI 工具，你会拿它整理会议、查文件，还是写点代码？

#AI知识"""
    elif platform == "微信" and concept == "模型量化":
        body = f"""{q}

假设你要把一张收据记到账本上，格子太小，金额只能填整数。九块八和十块一都记成十块，单看一行好像差不多，拿去和银行流水核对时，问题就出来了。

{fact}项目说明里有这样一句：

> {excerpt}

看到模型相关的精度标记时，我会先问两个问题：究竟把什么变小了？省下来的空间，换走了哪些细节？

## 模型里有很多需要保存的数

一个训练好的模型里有大量参数，推理时要读取它们做计算。每个参数用多少个二进制位来存，会直接影响这部分数据占用的空间。

{why}

上面的账本只是个类比。真正的量化不一定按十进制取整，也不会把所有数都用同一个刻度记录。它可能把一组数映射到一个较小的取值范围，再用额外的缩放参数把它们近似还原。

## 从 16 位换到 4 位，到底能省多少？

**{steps.replace("|", " → ")}**

我们只算一道纸面题。假设有一千个数，原来每个用十六位，合起来是一万六千位。现在每个只用四位，这一部分就只剩四千位。

注意这里的分母。缩小到四分之一的，是这组数本身。模型文件还要保存额外的信息，运行时也要容纳缓存和中间结果。有些层可能继续保留更高精度。不能拿这道算术题直接预测整台电脑的内存占用。

## 有些误差会传到最后一句话里

语言模型会给下一个可能出现的词元打分。如果两个候选项原本就很接近，数值变化可能让它们交换位置。前面选了不同的词，后面看到的输入也跟着变了。这是答案可能不同的一个原因，随机采样同样会带来变化。

## 用一份小表格做判断

{case}

固定提示词和采样设置，先用同一个版本重复几轮，看看它自身的波动。再换精度版本。记录{check}，别只看哪次回答更长。对金额这种有明确答案的任务，逐格核对会比凭印象打分更直接。

{risk}。设备是否支持对应的低精度运算，转换过程中是否需要额外开销，都会影响体验。拿到一条评测时，记得看清楚它写的设备、任务和模型版本。

我的取舍很简单：先写下哪些错误不能接受，再从符合要求的版本里找更省资源的那个。换成你，会拿什么问题考一考瘦身后的模型？

#AI知识"""
    elif platform == "微信":
        body = f"""{q}

{fact}如果你也在关注 {s}，看到版本号和一大串更新说明，可能更想问一句：这跟我手头的事情有什么关系？

## 从一条更新读起

原文里有这样一段短摘录：

> {excerpt}

这段材料能告诉我们维护者写了什么。至于换到你的电脑、你的资料，结果会不会一样，还得单独验证。借这个机会，我想拆开讲讲其中一个值得弄明白的概念——{concept}。

## 先看一个身边的场景

{case}

把自己放在验收结果的那个人的位置上，哪一个细节出错，会让你决定把整件事重做一遍？我会先写下这几个检查项：{check}。把它们留在手边，等会儿再看。

## 它在背后做了什么

{why}

把过程画成一张简图，大致可以按这个顺序读：

**{steps.replace("|", " → ")}**

第一步，看看送进去的东西对不对。到了中间那一步，先停一下，问问自己能不能看到这一环节留下的记录。最后再把结果和刚才写下的检查项逐个对上。图里省略了具体产品的工程细节，不同版本的实现也会有差别。

## 留十分钟，做一次有对照的尝试

先挑一份你知道正确答案、又可以公开的材料。开一个空白记录，左边写预期，右边留给实际结果。用上面的例子走一次，遇到无法观察的环节，就把它标成未知。

第二轮只改一个条件。比如保留原来的要求，换掉一条输入。别急着把两次回答都改成自己想看的样子，先记下差异出现在哪一步。如果重复几次结果都不一样，也把这种波动记下来。

再回去看一下{check}。哪一项可以直接量出来？哪一项要靠人判断？把两类分开，下次换工具时就能沿用同一套标准。

## 容易踩的坑

{risk}。一次成功只能说明那一次的条件恰好满足。涉及客户资料、生产文件或者会花钱的操作，先换成脱敏样本，把执行权限收紧，最后的决定留给自己。

我觉得学一个 AI 概念最有用的时刻，是下次碰到异常时，能说出第一步要检查什么。回到开头这个问题，如果只能看一个环节，你会先看哪一步？欢迎带上场景聊聊。

#AI知识"""
    else:
        titles = [
            f"{concept}，一张图看懂",
            f"{s} 更新，普通人看什么？",
            f"3 步拆解{concept}",
            f"新手怎么验证{concept}？",
            f"{concept}容易踩的坑",
        ]
        body = f"""{q}

📌 先说消息
{fact}看完更新说明，先把版本号放一边，来拆一个能用上的知识点。

🔍 {concept}怎么理解？
{why}

顺着图读一遍：{steps.replace("|", " → ")}。

🧪 可以这样试
{case}

拿张纸画两列，左边写预期，右边记实际结果。第二次只改一个条件，分别看一下{check}。如果有一步看不到结果，就标上“未知”，别靠猜。

⚠️ 一个容易忽略的细节
{risk}。先用不含隐私的测试材料试一遍，别把一次结果当成通用结论。

如果是你，最想拿哪个日常任务做对照？"""
    return dict(
        title=titles[0],
        titles=titles,
        intro=intro,
        body=body,
        tags="#AI知识 #" + concept + " #AI学习",
        comment=f"资料来自 {s}，想继续拆解{steps.split('|')[1]}吗？",
    )


def save(c, aid, **changes):
    old = d.one(c, d.articles, id=aid)
    if d.one(c, d.published, article=aid):
        raise ValueError("已发布内容只读")
    rev = old["rev"] + 1
    d.edit(
        c,
        d.articles,
        aid,
        **changes,
        rev=rev,
        state="待审核",
        updated=d.now(),
        fact_check="待核验",
        review=[],
    )
    snapshot = d.one(c, d.articles, id=aid)
    d.add(c, d.versions, article=aid, rev=rev, snapshot=snapshot)
    d.put(c, d.drafts, dict(article=aid), rev=rev, status="待审核", updated=d.now())
    return rev


def write(tid, platform):
    with d.engine.connect() as c:
        old = d.one(c, d.articles, topic=tid, platform=platform)
        if old:
            return old["id"]
        note = d.one(c, d.notes, topic=tid)
        t = d.one(c, d.topics, id=tid)
        e = d.one(c, d.events, id=t["event"])
        k = d.one(c, d.cards, topic=tid)
        cfg = d.config(c)
        count = c.scalar(
            d.sa.select(d.sa.func.count())
            .select_from(d.articles)
            .where(d.articles.c.created.startswith(d.now()[:10]), d.articles.c.platform == platform)
        )
        if count >= cfg["limits"][3 if platform == "微信" else 4]:
            raise ValueError(platform + " 已达每日创作上限")
    if not note:
        research(tid)
        with d.engine.connect() as c:
            note = d.one(c, d.notes, topic=tid)
    fields = models.improve(note, compose(e, k, note, platform), platform)
    with d.engine.begin() as c:
        aid = d.add(c, d.articles, topic=tid, platform=platform, rev=0)
        save(c, aid, **fields)
        d.edit(c, d.topics, tid, stage="已创作")
        return aid


def review(aid):
    with d.engine.connect() as c:
        original = d.one(c, d.articles, id=aid)
        evidence = d.one(c, d.notes, topic=original["topic"])["evidence"]
    remarks = models.call(
        "REVIEW",
        str(evidence) + "\n" + original["body"],
        750,
        "独立检查逻辑、事实、引用、原创风险、可读性与平台适配。列出待查事项，绝不替人确认。",
    )
    with d.engine.begin() as c:
        a = d.one(c, d.articles, id=aid)
        note = d.one(c, d.notes, topic=a["topic"])
        body = a["body"]
        low, high = (800, 1600) if a["platform"] == "微信" else (300, 700)
        checks = [
            ("篇幅", f"{len(body)} 字", low <= len(body) <= high),
            ("资料", note["status"] if note else "缺少来源", a["fact_check"] == "已核验"),
            ("可读性", "段落最长不超过 230 字", max(map(len, body.splitlines())) <= 230),
            ("逻辑", "有提问和验证步骤", "？" in body and any(w in body for w in ["对照", "核对", "检查"])),
            (
                "平台",
                "知识标签与配图",
                "#AI知识" in (a["tags"] + body)
                and len(d.rows(c, d.assets, d.assets.c.article == aid)) >= (2 if low == 800 else 5),
            ),
            ("表达", "检查夸大或虚构经历", not re.search("我实测|我赚|全网第一|100%|绝对有效", body)),
        ]
        prev = d.rows(
            c,
            d.articles,
            (d.articles.c.id != aid) & (d.articles.c.platform == a["platform"]),
            d.articles.c.id.desc(),
            50,
        )
        similarity = max((SequenceMatcher(None, body, p["body"]).ratio() for p in prev), default=0)
        checks.append(("历史重复", f"与近 50 篇最高相似度 {similarity:.0%}", similarity < 0.7))
        if a["rev"] != original["rev"]:
            raise ValueError("审核期间稿件已修改")
        if remarks:
            checks.append(("模型意见", remarks[:800], False))
        d.edit(c, d.articles, aid, review=checks)
    return f"#{aid} 规则检查 {sum(bool(ch[2]) for ch in checks)}/{len(checks)}，需人工确认"
