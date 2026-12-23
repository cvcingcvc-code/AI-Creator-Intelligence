from collections import defaultdict

import db as d


def report(c):
    latest = {m["article"]: m["metrics"] for m in d.rows(c, d.performance, order=d.performance.c.id)}
    scores = defaultdict(list)
    records = []
    for aid, metrics in latest.items():
        a = d.one(c, d.articles, id=aid)
        card = d.one(c, d.cards, topic=a["topic"])
        line = {
            "title": a["title"],
            "platform": a["platform"],
            "concept": card["concept"],
            "metrics": metrics,
        }
        for num, den, name in [
            ("收藏", "阅读", "收藏率"),
            ("阅读", "曝光", "阅读率"),
            ("分享", "阅读", "分享率"),
        ]:
            if num in metrics and metrics.get(den, 0) > 0:
                line[name] = round(metrics[num] * 100 / metrics[den], 2)
                scores[name].append(line)
        records.append(line)
    advice = []
    for name, values in scores.items():
        for platform in ("微信", "小红书"):
            group = [v for v in values if v["platform"] == platform]
            if len(group) < 2:
                continue
            best = max(group, key=lambda r: r[name])
            advice.append(
                f"{platform} · {len(group)} 篇可比记录中，《{best['title']}》的{name}最高（{best[name]}%）。可尝试追踪{best['concept']}，样本仅供参考。"
            )
    return {
        "records": records,
        "advice": advice,
        "message": "暂无数据" if not records else "仅统计手动回填的最新累计值，不推断因果",
    }
