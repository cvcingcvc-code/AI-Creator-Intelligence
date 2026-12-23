"""Live, public metadata checks. Run explicitly, separately from offline unit tests."""

import os
import sys
import tempfile
from pathlib import Path


def run(directory):
    os.environ.update(
        PULSE_DATA=directory,
        PULSE_DATABASE_URL="",
        PULSE_ENABLE_PAID="",
        PULSE_ENABLE_LOCAL="",
        SEARCH_API_KEY="",
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import catalog
    import channels
    import collector
    import db as d
    import editorial
    import evidence
    from webread import Reader

    assert d.DATA == Path(directory).resolve() and d.engine.dialect.name == "sqlite"
    d.init()
    active = {s.name: s for s in catalog.CATALOG.values() if s.kind in {"acl", "journal"}}
    with d.engine.begin() as c:
        c.execute(d.sources.update().values(enabled=d.sources.c.name.in_(list(active))))
    print(collector.collect(force=True))
    print(editorial.analyze())
    with d.engine.connect() as c:
        samples = {}
        for event, refs in evidence.references(c).items():
            for ref in refs:
                samples.setdefault(ref["name"], (d.one(c, d.topics, event=event)["id"], ref["id"]))
    problems = []
    for name, source in active.items():
        if name not in samples:
            problems.append(name + " 缺少样本")
            continue
        tid, key = samples[name]
        editorial.research(tid)
        with d.engine.connect() as c:
            note = d.one(c, d.notes, topic=tid)
            check = next(e for e in note["evidence"] if e["id"] == key)
        print(name, check["status"], check["published"] or check["time_hint"])
        if source.attribution == "聚合线索":
            if check["verified"] or "仍需查证" not in check["status"]:
                problems.append(name + " 日报条目待复核")
        elif not (check["verified"] and "同源" in check["status"]):
            problems.append(name + " 资料未匹配")
    spec = next(s for s in catalog.CATALOG.values() if s.name == "Claude Code")
    reader = Reader()
    doc = reader.get(spec.alternatives[0])
    entries = list(channels.parse(spec, doc, reader))
    assert entries and all(v.meta["version"] for v in entries)
    print("Claude Code 官方备用", len(entries), entries[0].title)
    d.engine.dispose()
    if problems:
        raise RuntimeError("，".join(problems))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(tmp)
