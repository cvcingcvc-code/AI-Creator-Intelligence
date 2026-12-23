"""Read recent and historical project material from registered, public channels only."""

import os
import sys
import tempfile
from pathlib import Path


def data(folder):
    folder = Path(folder).resolve()
    assert not (folder / "pulse.db").exists()
    os.environ.update(
        PULSE_DATA=str(folder),
        PULSE_DATABASE_URL="",
        PULSE_ENABLE_PAID="",
        PULSE_ENABLE_LOCAL="",
        SEARCH_API_KEY="",
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import catalog
    import collector
    import db as d
    import editions
    import editorial
    import evidence
    from webread import ReadError, get_bytes

    assert d.DATA == folder and d.engine.dialect.name == "sqlite"
    d.init()
    targets = set(catalog.INDUSTRY_RELEASES) | set(catalog.BULLETINS)
    with d.engine.begin() as c:
        c.execute(d.sources.update().values(enabled=d.sources.c.name.in_(targets)))
        d.put(c, d.settings, dict(name="config"), value=d.config(c) | {"paused": True})
    print(collector.collect(force=True))
    print(editorial.analyze())
    with d.engine.connect() as c:
        events = evidence.references(c)
        before = len(d.rows(c, d.raw))
        ids = {t["event"]: t["id"] for t in d.rows(c, d.topics)}
        print("records", before, "events", len(events), "observations", len(d.rows(c, d.observations)))
    chosen = {}
    issues = []
    warnings = []
    bilingual = 0
    for eid, refs in events.items():
        if len(refs) > 1:
            coverage = evidence.coverage(refs)
            print("merged", ids[eid], refs[0]["title"], coverage["owners"])
            if len({r["owner"] for r in refs}) == 1:
                assert len(coverage["owners"]) == 1
        for r in refs:
            if r["name"] in catalog.BULLETINS:
                assert editions.revision(r)
            if r["name"] in catalog.PROJECT_FIELDS:
                field = catalog.PROJECT_FIELDS[r["name"]]
                assert r["project_field"] == field and field in r["tags"]
            if r["parallel_warning"]:
                warnings.append(r)
                continue
            bilingual += bool(r["parallel"])
            if r["name"] not in chosen or (not chosen[r["name"]]["parallel"] and r["parallel"]):
                chosen[r["name"]] = r
    print("bilingual", bilingual, "needs comparison", len(warnings))
    for name in sorted(targets):
        ref = chosen.get(name)
        if not ref:
            issues.append(name + " 无可复查条目")
            continue
        try:
            status, verified = evidence.check_page(ref, get_bytes)
            print(name, ref["published"] or ref["time_hint"], status)
            if not verified:
                issues.append(name + " 未确认")
        except (ReadError, ValueError, TimeoutError) as exc:
            issues.append(name + " " + type(exc).__name__)
    for r in warnings[:3]:
        status, verified = evidence.check_page(r, get_bytes)
        print("待核", r["name"], status)
        assert not verified
    print(collector.collect(force=True))
    with d.engine.connect() as c:
        print("after", len(d.rows(c, d.raw)), "new", len(d.rows(c, d.raw)) - before)
        assert not any(d.one(c, t) for t in [d.usage, d.articles, d.distribution, d.published])
    d.engine.dispose()
    if issues:
        raise RuntimeError("，".join(issues))
    print("PASS", len(chosen), "public channels read and checked")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        data(tmp)
