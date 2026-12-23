"""Line-level prompts for the editor. Neither matching text nor a model can sign off."""

import re
from urllib.parse import parse_qsl, urlsplit

import db as d
from correlate import digest
from webread import public_url
from writing import guard, production

# Prefer a small number of explicit checks to guessing whether something is true.
RATES = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:[%％]|倍|万人|亿人|亿美元|万次|万条|万元|亿次)|百分之[零〇一二三四五六七八九十百点]+"
)
STATS = re.compile(
    r"(?:点赞|粉丝|阅读量|播放量|新增用户|好评率|转化率|曝光量|收入|成本|有效率|准确率|成功率|提速|减少|增长|提升|下降|降低|节约|快了).{0,12}[0-9０-９]|[0-9０-９]+.{0,6}(?:点赞|阅读量|次收藏|粉丝|用户|人在用)"
)
# Commercial assertions can be phrased without a percentage, without a percent change
# or in Chinese numbers. Route them to the manual check even when a reviewer misses them.
SALES_TERM = (
    r"(?:销量|销售额|售出|卖出|卖掉|成交|月活|日活|注册数|注册用户|付费用户|下载量|授权数|营收|融资额|订阅量)"
)
SALES_QUANTITY = r"(?:\d+(?:[.,]\d+)*|[一二三四五六七八九十百千万亿两]+[百千万亿])\s*[十百千万亿]?"
SALES = re.compile(
    rf"{SALES_TERM}.{{0,14}}?{SALES_QUANTITY}|{SALES_QUANTITY}.{{0,6}}?{SALES_TERM}"
    rf"|{SALES_QUANTITY}\s*(?:人订阅|人购买|个授权|份授权|次下载|次激活|名客户|名订阅者)"
)
HANDS_ON = re.compile(
    r"(?:我|本人|小北|我们)(?:本人|之前|刚刚|昨天|上周|上个月|最近|已经|连续|亲自|上次|自己|在.{1,6})?(?:用了|试了|装了|买了|见过|用它|体验了|测了|观察到|发现|花了|跑了|实测|看到了|做了个实验|赚到|服务的客户)"
)
CONFIRMED = re.compile(
    r"已被证实|经过验证|证实了|已经证实|实测结果|权威认证|保证.{0,6}准确|全球首款|唯一一款|所有人都|普遍认为|一致好评|完美解决|确保不会|零误差|永远不会"
)
SECRET = re.compile(
    r"(?:secret|password|signature|signed|token|api[-_]?key|credential|authorization|cookie|session|^code$|^key$|^auth$|^sig$)",
    re.I,
)


def risk_phrases(text):
    text = guard.normalized(text)
    tags = []
    if RATES.search(text) or STATS.search(text) or SALES.search(text):
        tags.append("数值或效果")
    if HANDS_ON.search(text) or re.search("亲测|我的经历|我的客户|我曾经|亲历|亲身|我实测", text):
        tags.append("个人经历")
    if CONFIRMED.search(text) or guard.CLAIMS.search(text):
        tags.append("来源或绝对表述")
    if re.search(r"https?://|www\.", text, re.I):
        tags.append("外部链接")
    return tags


def references(note):
    report = note.get("findings") or {}
    if not isinstance(report, dict):
        report = {}
    return dict(
        status=report.get("独立核验") or "旧资料未区分独立性，需人工核对原文",
        scope=report.get("原始核对") or "缺少结构化原始核对记录",
        pending=report.get("待核问题") or "请检查原文、归属和时间",
        attribution=report.get("证据归属"),
        versions=report.get("版本对照"),
        comparisons=(note.get("evidence") or [{}])[0].get("comparisons") or [],
    )


def parts(article, assets):
    for label, key in [
        ("标题", "title"),
        ("摘要", "intro"),
        ("正文", "body"),
        ("首评", "comment"),
        ("标签", "tags"),
    ]:
        yield label, article.get(key) or ""
    for number, asset in enumerate(assets, 1):
        yield f"配图 {number} · {asset['kind']}", asset["heading"] + "\n" + asset["content"]


def cues(c, article, origin, note):
    out = []

    def add(key, label, location, excerpt, why, required=False):
        out.append(
            dict(key=key, label=label, location=location, excerpt=excerpt[:480], why=why, required=required)
        )

    context = origin["context"] if origin else {}
    fact = context.get("fact") or ""
    present = article["body"].count(fact) == 1 if fact else None
    add(
        "source",
        "来源陈述",
        "正文",
        fact or note["evidence"][0].get("title") or article["title"],
        "原消息句已更改、删除或重复。核对改后文字及版本，记录保留、修改或删除的理由。"
        if present is False
        else "来源、时间和适用条件需要对照原始材料。保留原句不代表内容已获证实。"
        if present
        else "旧稿缺少写作快照，请对照当前研究材料与原链接。",
        present is False,
    )
    if context.get("exercise"):
        add(
            "lesson",
            "教学示例",
            "创作依据",
            context["exercise"],
            "对照实际正文检查条件和限制。用于解释的练习不等同于作者实测。",
        )
    if context.get("caution"):
        add(
            "boundary",
            "适用范围",
            "创作依据",
            context["caution"],
            "读者能否分清来源写明的功能、作者解释和仍需验证的效果？",
        )
    assets = d.rows(c, d.assets, d.assets.c.article == article["id"], d.assets.c.position)
    initial = d.one(c, d.versions, article=article["id"], rev=origin["rev"]) if origin else None
    original = initial["snapshot"] if initial else {}
    baseline = dict(parts(original, []))
    changes = 0
    # Bound sentences separately, even for Markdown without newline characters.
    for label, value in parts(article, assets):
        additions = guard.additions(baseline.get(label, ""), value) if label in baseline and original else {}
        for number, line in enumerate(value.splitlines(), 1):
            for pos, m in enumerate(re.finditer(r"[^。！？!?\n]{1,320}[。！？!?]?", line), 1):
                sentence = m.group().strip()
                if not sentence:
                    continue
                tags = risk_phrases(sentence)
                if additions and guard.numeric(sentence).keys() & additions.keys():
                    tags.append("新增数字")
                if not tags:
                    continue
                changes += 1
                if changes > 24:
                    continue
                place = label + (f" · 第 {number} 行" if label == "正文" else "")
                key = digest(f"{label}|{number}|{pos}|{sentence}")
                add(
                    key,
                    "、".join(tags),
                    place,
                    sentence,
                    "核对数据出处、时间、计算口径或个人记录。举例需写清假设。缺少依据时请改写或删除。",
                    True,
                )
    if changes > 24:
        add(
            "overflow",
            "需要分批核查",
            "整篇",
            f"发现 {changes} 处线索，当前列出前 24 处。",
            "请先拆分过长内容或减少未核对的断言，再保存新版本。",
            True,
        )
    return out


def report(c, article):
    entry = production.origin(c, article)
    note = entry["note"] if entry else production.sources(c, article)
    if not note or not note.get("evidence"):
        raise ValueError("稿件缺少研究依据，无法确认")
    findings = cues(c, article, entry, note)
    t = d.fact_log
    latest = {}
    # Keep the last decision per claim, regardless of the size of the visible history.
    stmt = (
        d.sa.select(d.sa.func.max(t.c.id))
        .where(t.c.article == article["id"], t.c.rev <= article["rev"])
        .group_by(t.c.claim)
    )
    for row in d.rows(c, t, t.c.id.in_(stmt)):
        latest[row["claim"]] = row
    history = d.rows(c, t, t.c.article == article["id"], t.c.id.desc(), 50)
    unresolved = 0
    for item in findings:
        prior = latest.get(item["key"])
        mark = prior if prior and prior["rev"] == article["rev"] else None
        if not mark and prior and prior["outcome"] == "存疑" and prior["excerpt"] == item["excerpt"]:
            item["required"] = True
            item["objection"] = prior
        closed = mark and mark["outcome"] == "已核对"
        pending = bool((item["required"] and not closed) or (mark and mark["outcome"] == "存疑"))
        unresolved += int(pending)
        item.update(decision=mark, pending=pending)
    return dict(
        items=findings,
        source=references(note),
        pending=unresolved,
        history=history,
        rev=article["rev"],
        signoff=latest.get("all")
        if article["fact_check"] == "已核验" and latest.get("all", {}).get("rev") == article["rev"]
        else None,
    )


def link_only(url):
    if not url.strip():
        return ""
    clean = public_url(url.strip())
    if any(SECRET.search(k) for k, _ in parse_qsl(urlsplit(clean).query, keep_blank_values=True)):
        raise ValueError("请提供不含登录信息或临时授权参数的公开链接")
    return clean


def record(c, article, key, outcome, reason, url, last):
    if article["state"] != "待审核":
        raise ValueError("只能核对待审核版本。已确认的稿件请先退回")
    data = report(c, article)
    item = next((item for item in data["items"] if item["key"] == key), None)
    if not item or key == "overflow":
        raise ValueError("请检查当前版本的核对项")
    if (item["decision"] or {}).get("id", 0) != last:
        raise ValueError("这条核对意见已有修改，请刷新后重试")
    note = reason.strip()
    if len(note) < 4:
        raise ValueError("请写下核对依据、适用条件或存疑原因，至少四个字符")
    if outcome not in ("存疑", "已核对"):
        raise ValueError("核对结果无效")
    d.add(
        c,
        d.fact_log,
        article=article["id"],
        rev=article["rev"],
        claim=key,
        location=item["location"],
        label=item["label"],
        excerpt=item["excerpt"],
        outcome=outcome,
        reason=note,
        link=link_only(url),
        extra={},
    )
    d.edit(c, d.articles, article["id"], fact_check="待核验", updated=d.now(), review=[])


def require_resolved(c, article):
    result = report(c, article)
    if result["pending"]:
        raise ValueError(f"还有 {result['pending']} 项待核对。请查看事实核对，记录依据或编辑后重新保存。")
    return result


def decision(c, article, outcome, text=""):
    state = require_resolved(c, article) if outcome == "已核验" else None
    d.add(
        c,
        d.fact_log,
        article=article["id"],
        rev=article["rev"],
        claim="all",
        location="整篇",
        label="人工确认" if state else "退回",
        excerpt=article["title"],
        outcome=outcome,
        reason=text,
        link="",
        extra={"decisions": [i["decision"]["id"] for i in state["items"] if i["decision"]]} if state else {},
    )
    d.edit(c, d.articles, article["id"], fact_check="已核验" if state else "待核验", updated=d.now())
