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
