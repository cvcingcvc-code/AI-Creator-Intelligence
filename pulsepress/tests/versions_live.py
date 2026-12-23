"""Compare one eligible version per registered public package. Does not download packages."""

import os
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path


def run(tmp):
    os.environ.update(
        PULSE_DATA=tmp, PULSE_DATABASE_URL="", PULSE_ENABLE_PAID="", PULSE_ENABLE_LOCAL="", SEARCH_API_KEY=""
    )
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import collector
    import db as d
    import distribution_evidence as versions
    import evidence
    import scoring
    from webread import get_bytes

    assert d.DATA == Path(tmp).resolve() and d.engine.dialect.name == "sqlite"
    d.init()
    names = set(versions.BREW) | set(versions.CONDA) | set(versions.WIN)
    with d.engine.begin() as c:
        c.execute(d.sources.update().values(enabled=d.sources.c.name.in_(list(names))))
    print(collector.collect(force=True))
    with d.engine.connect() as c:
        samples = {}
        for rows in evidence.references(c).values():
            for ref in rows:
                if not ref["version"] or scoring.release_info(ref):
                    continue
                for item in versions.requests_for(ref):
                    samples.setdefault(item.name, item)
    counts = Counter()
    for sample in samples.values():
        row = versions.compare(sample, get_bytes)
        print(sample.project, sample.owner, sample.expected, row.get("version"), row["alignment"])
        counts[row["alignment"]] += 1
        if row.get("issue") in ("rate_limit", "blocked", "proxy_denied"):
            break
        time.sleep(0.35)
    d.engine.dispose()
    print("对照清单", len(samples), dict(counts))
    if counts["一致"] < 1 or counts["未核到"] or counts.total() != len(samples):
        raise SystemExit("部分清单需要复核")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(tmp)
