"""Always put deterministic tests on a private SQLite database, even with a local .env."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sqlalchemy as sa

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    PULSE_DATA=tmp.name,
    PULSE_DATABASE_URL="",
    PULSE_PASSWORD="",
    PULSE_VIEWER_PASSWORD="",
    WECHAT_APPID="",
    WECHAT_SECRET="",
    PULSE_ENABLE_PAID="",
    SEARCH_API_KEY="",
    PULSE_ENABLE_LOCAL="",
)
for role in ("TEXT", "REVIEW", "EMBED", "IMAGE"):
    for key in ("API_KEY", "BASE_URL", "MODEL", "PROVIDER", "MODELS", "USD_PER_MILLION", "USD_EACH"):
        os.environ[role + "_" + key] = ""
        os.environ[role + "_ALT_" + key] = ""

import db as d


class Isolated(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        engine = sa.create_engine("sqlite:///" + str(Path(directory.name) / "unit.db"))
        self.addCleanup(engine.dispose)
        self.enterContext(patch.object(d, "engine", engine))
        self.enterContext(patch.object(d, "DATA", Path(directory.name)))
        sa.event.listen(engine, "connect", d.configure)
        d.init()
        with engine.begin() as c:
            c.execute(d.sources.update().values(enabled=False))

    def use(self, *names):
        with d.engine.begin() as c:
            c.execute(d.sources.update().values(enabled=d.sources.c.name.in_(names)))


def sample_draft(test, platform="微信", pictures=True):
    """One isolated article, using explicit synthetic source metadata. No outbound traffic."""
    import collector
    import editorial as ed
    import visuals

    test.use("Claude Code")
    record = (
        "Claude Code v1.0 context window",
        "https://github.com/anthropics/claude-code/releases/tag/v1.0",
        d.now(),
        "Context window. Test data only.",
        None,
    )
    with patch("collector.fetch", return_value=([record], None)):
        collector.collect()
    ed.analyze()
    with patch("editorial.get_bytes", return_value=b"<title>test</title>"):
        ed.research(1)
    aid = ed.write(1, platform)
    if pictures:
        visuals.generate(aid)
    ed.review(aid)
    return aid
