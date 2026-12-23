"""Populate a new, isolated workspace with public counters from GitHub releases."""

import os
import sys
import tempfile
from pathlib import Path


def collect():
    import collector
    import db as d
    import editorial

    assert os.getenv("PULSE_DATA") and d.DATA != d.ROOT / "data" and not (d.DATA / "pulse.db").exists()
    assert d.engine.dialect.name == "sqlite" and not os.getenv("PULSE_DATABASE_URL")
    d.init()
    with d.engine.begin() as c:
        assert not d.one(c, d.raw)
        c.execute(d.sources.update().values(enabled=d.sources.c.kind == "github"))
        d.put(c, d.settings, dict(name="config"), value=d.config(c) | dict(paused=True))
    for force in [True, False, True]:
        print(collector.collect(force=force))
        print(editorial.analyze())
    with d.engine.connect() as c:
        print("samples", len(d.rows(c, d.activity_samples)), "raw", len(d.rows(c, d.raw)))
        assert not any(d.one(c, t) for t in [d.usage, d.articles, d.distribution, d.published])


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(
            PULSE_DATA=tmp,
            PULSE_DATABASE_URL="",
            PULSE_ENABLE_PAID="",
            PULSE_ENABLE_LOCAL="",
            SEARCH_API_KEY="",
        )
        collect()
