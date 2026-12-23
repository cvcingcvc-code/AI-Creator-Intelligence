"""Explicit synthetic data for offline Playwright runs in new test-results directories only."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
where = Path(os.environ["PULSE_DATA"]).resolve()
if (
    not where.is_relative_to(root / "test-results")
    or not where.name.startswith("tmp")
    or (where / "pulse.db").exists()
    or os.getenv("PULSE_DATABASE_URL")
    or os.getenv("PULSE_ENABLE_LOCAL")
    or os.getenv("PULSE_ENABLE_PAID")
):
    raise RuntimeError("仅允许全新隔离测试目录")
sys.path.insert(0, str(root))
import collector
import db as d
import editorial as ed
import visuals


def seed():
    if d.engine.dialect.name != "sqlite" or d.DATA != where or os.environ.get("PULSE_ENABLE_PAID"):
        raise RuntimeError("测试环境未隔离")
    d.init()
    with d.engine.begin() as c:
        d.put(c, d.settings, dict(name="config"), value=d.config(c) | dict(paused=True, mode="手动"))
        c.execute(d.sources.update().values(enabled=d.sources.c.name == "Claude Code"))
    sample = (
        "Claude Code · 合成测试 v1.1 · context window",
        "https://github.com/anthropics/claude-code/releases/tag/v1.1",
        d.now(),
        "Synthetic fixture. Context window.",
        None,
    )
    with patch("collector.fetch", return_value=([sample], None)):
        collector.collect()
    ed.analyze()
    with patch("editorial.get_bytes", return_value=b"<title>fixture</title>"):
        ed.research(1)
    for platform in ("微信", "小红书"):
        aid = ed.write(1, platform)
        visuals.generate(aid)
        ed.review(aid)
    with d.engine.connect() as c:
        assert not d.one(c, d.usage)
        assert not d.one(c, d.distribution)
        assert not d.one(c, d.published)


if __name__ == "__main__":
    seed()
