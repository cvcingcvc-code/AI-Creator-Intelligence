"""Live project/model cross-reading, scoped to known release and bulletin subscriptions.

Never counts a reverse pair twice. Tests presence, not tool support or measured performance.
"""

import os
import sys
import tempfile
from pathlib import Path


def run(tmp):
    os.environ.update(
        PULSE_DATA=tmp, PULSE_DATABASE_URL="", PULSE_ENABLE_PAID="", PULSE_ENABLE_LOCAL="", SEARCH_API_KEY=""
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import collector
    import db as d
    import editorial
    import model_mentions as mm
    import radar

    assert d.engine.dialect.name == "sqlite" and d.DATA == Path(tmp).resolve()
    d.init()
    with d.engine.begin() as c:
        c.execute(d.sources.update().values(enabled=d.sources.c.name.in_(list(mm.SOURCES))))
    print(collector.collect(force=True))
    print(editorial.analyze())
    with d.engine.connect() as c:
        first = radar.matches(c, evidence="型号对读", order="评分")
        print("候选事件", first["total"], "抽读最多 12 个不同入口")
    pairs = {}
    seen = set()
    names = set()
    inspected = 0
    for topic in first["items"]:
        tid = topic["topic"]
        if inspected >= 12:
            break
        with d.engine.connect() as c:
            data = d.one(c, d.events, id=topic["id"])["analysis"]
            main = data["observation"]
            if all(tuple(sorted((main, h["reference"]))) in seen for h in data["model_peers"]):
                continue
        inspected += 1
        editorial.research(tid)
        with d.engine.connect() as c:
            note = d.one(c, d.notes, topic=tid)
            assert note["status"] == "待人工核验"
            for check in note["evidence"][0].get("comparisons", []):
                a, b = check["lead"], check["other"]
                assert a["owner"] != b["owner"] and a["id"] == main
                ids = tuple(sorted((a["id"], b["id"])))
                seen.add(ids)
                key = check["key"]
                pair = ids + (key,)
                if pair in pairs:
                    continue
                pairs[pair] = check["matched"]
                if check["matched"]:
                    names.update([a["owner"], b["owner"]])
                    for side in (a, b):
                        assert side["term"] and side["term"] in side["excerpt"] and len(side["excerpt"]) < 205
                print(a["name"], b["name"], check["label"], check["reason"])
    print(
        "不同记录组合",
        len(seen),
        "记录与型号组合",
        len(pairs),
        "双方原文提及",
        sum(pairs.values()),
        "发布主体",
        len(names),
    )
    assert any(pairs.values()), "此轮没有可复核的型号组合"
    print("Live model mentions PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(folder)
