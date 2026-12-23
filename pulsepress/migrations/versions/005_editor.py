"""Versioned editorial provenance and idempotent automatic inference."""

from alembic import op

import db

revision = "005"
down_revision = "004"


def upgrade():
    for table in (db.model_requests, db.origins, db.review_runs):
        table.create(op.get_bind(), checkfirst=True)
