"""Source health, citation provenance and reusable fingerprints."""

from alembic import op

import db

revision = "003"
down_revision = "002"


def upgrade():
    for table in (db.source_checks, db.observations, db.features):
        table.create(op.get_bind(), checkfirst=True)
