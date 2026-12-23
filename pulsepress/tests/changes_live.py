"""Compare public preselected release statements with fresh canonical notes, in a new workspace."""

import os
import sys
import tempfile
from pathlib import Path


def seed():
    import db as d
    from writing.changes import RULES

    d.init()
    with d.engine.begin() as c:
        c.execute(
            d.sources.update().values(
                enabled=d.sources.c.name.in_(sorted({r.project for r in RULES.values()}))
            )
        )
        d.put(
            c,
            d.settings,
            dict(name="config"),
            value=d.config(c) | {"paused": True, "writing_mode": "本地专题"},
        )


def run(folder):
    os.environ.update(
        PULSE_DATA=folder,
        PULSE_DATABASE_URL="",
        PULSE_ENABLE_PAID="",
        PULSE_ENABLE_LOCAL="",
        SEARCH_API_KEY="",
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import collector
    import db as d
    import editorial as ed
    import visuals
    from writing import production, quality

    assert d.DATA == Path(folder).resolve() and d.engine.dialect.name == "sqlite"
    seed()
    print(collector.collect(force=True))
    print(ed.analyze())
    with d.engine.connect() as c:
        ranked = ed.ranked(c)
    print("候选", len(ranked))
    owners = set()
    matched = set()
    results = {"微信": [], "小红书": []}
    for topic in ranked:
        tid = topic["id"]
        ed.research(tid)
        with d.engine.connect() as c:
            event = d.one(c, d.events, id=topic["event"])
            note = d.one(c, d.notes, topic=tid)
            card = d.one(c, d.cards, topic=tid)
            ref = note["evidence"][0]
            assert note["status"] == "待人工核验"
            for platform, items in results.items():
                fields = ed.compose(event, card, note, platform)
                assert not quality.requirements(fields, platform), tid
                ctx = production.plan(c, tid, event, card, note, platform, fields)[0]
                assert fields["body"].count(ctx["fact"]) == 1
                items.append(fields)
                if change := ctx.get("change"):
                    owners.add(ref["owner"])
                    matched.add(tid)
                    assert change["quote"] in ref["excerpt"] and change["quote"] not in fields["body"]
                    assert ref["verified"] and ref["passages"]
                    print(tid, ref["name"], platform, change["key"], ctx["fact"])
                elif platform == "微信":
                    print(tid, ref["name"], "一般说明", ctx["fact"])
                if platform == "小红书":
                    items_v, _ = visuals.plan(
                        fields | {"platform": platform}, event, card, ref, fact=ctx["fact"]
                    )
                    assert items_v[1][2] == ctx["fact"]
                    kind, heading, content, template = items_v[1]
                    v = dict(
                        kind=kind,
                        heading=heading,
                        content=content,
                        template=template,
                        accent="#278175",
                        theme="薄荷",
                        position=1,
                        motif="材料",
                    )
                    assert visuals.render(v, platform, "小北的AI实验室")[:4] == b"\x89PNG"
    with d.engine.connect() as c:
        assert all(not d.one(c, t) for t in (d.usage, d.articles, d.distribution, d.published))
    for name, items in results.items():
        print(name, quality.stats(items))
    print("发布原句", len(matched), "总数", len(ranked), "发布主体", len(owners))
    assert matched, "本轮未取得直接原句，不能验证转述"
    print("Live release statements PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(folder)
