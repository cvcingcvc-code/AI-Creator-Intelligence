"""Exercise both local writers on newly collected candidates. No production data, no model calls."""

import argparse
import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch


def replay(days):
    """Advance the test clock on a fixed input set. Research still reads public metadata."""
    import db as d
    import editorial
    import jobs
    from writing.quality import stats

    today = datetime.now(d.TZ).replace(microsecond=0)
    print("固定来源快照，使用模拟日期")
    total = 0
    for index in range(days):

        class Shifted(datetime):
            @classmethod
            def now(cls, tz=None, day=today + timedelta(days=index)):
                return day.astimezone(tz) if tz else day.replace(tzinfo=None)

        with patch("db.datetime", Shifted), patch("scoring.datetime", Shifted):
            editorial.analyze()
            jobs.produce()
            with d.engine.connect() as c:
                count = len(d.rows(c, d.articles))
                limits = d.config(c)["limits"]
            jobs.produce()
            with d.engine.connect() as c:
                articles = d.rows(c, d.articles)
                assert len(articles) == count
                assert not d.one(c, d.published) and not d.one(c, d.distribution) and not d.one(c, d.usage)
                concepts = {d.one(c, d.cards, topic=a["topic"])["concept"] for a in articles}
                assert len(concepts) == count
                for i, platform in enumerate(("微信", "小红书")):
                    entries = [a for a in articles if a["platform"] == platform]
                    assert sum(a["created"].startswith(d.now()[:10]) for a in entries) <= limits[i + 3]
                    assert stats(entries)["repeats"] == 0
                print(f"模拟第 {index + 1} 天，新增 {count - total} 篇，重复补跑新增 0，累计 {count} 个角度")
                if count == total:
                    break
                total = count


def verify(root, days=0):
    os.environ.update(
        PULSE_DATA=root, PULSE_DATABASE_URL="", PULSE_ENABLE_PAID="", PULSE_ENABLE_LOCAL="", SEARCH_API_KEY=""
    )
    import collector
    import db as d
    import editorial
    import evidence
    import writing
    from writing.quality import requirements, stats

    if d.DATA != Path(root).resolve() or d.engine.dialect.name != "sqlite":
        raise RuntimeError("只允许在隔离的验证目录中运行")
    d.init()
    print(collector.collect(force=True))
    print(editorial.analyze())
    out = {p: [] for p in ("微信", "小红书")}
    with d.engine.connect() as c:
        ranked = editorial.ranked(c)
        refs = evidence.references(c)
        for topic in ranked:
            event = d.one(c, d.events, id=topic["event"])
            note = dict(evidence=refs[event["id"]])
            card = d.one(c, d.cards, topic=topic["id"])
            signal = writing.select(note["evidence"][0], card["concept"])
            assert not signal.lesson.manual, topic["id"]
            print(topic["id"], card["concept"], signal.describe())
            for platform in out:
                article = editorial.compose(event, card, note, platform)
                if issues := requirements(article, platform):
                    raise ValueError(f"选题 {topic['id']} · {platform} · {issues}")
                out[platform].append(article)
        assert not d.one(c, d.usage) and not d.one(c, d.articles) and not d.one(c, d.distribution)
    if days:
        replay(days)
    d.engine.dispose()
    return {p: stats(v) for p, v in out.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--replay",
        default=0,
        type=int,
        choices=range(0, 15),
        help="在固定实采数据上模拟多日创作，额外核对公开原文",
    )
    with tempfile.TemporaryDirectory() as data:
        result = verify(data, parser.parse_args().replay)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if any(m["count"] < 5 or m["repeats"] or m["maximum_overlap"] >= 0.2 for m in result.values()):
            raise SystemExit("数量不足或重复超限，请检查候选与专题")
