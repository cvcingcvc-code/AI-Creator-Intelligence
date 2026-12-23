"""Credential-free connection history and conservative per-call reservations."""

from alembic import op

import db

revision = "004"
down_revision = "003"


def upgrade():
    for table in (db.model_checks, db.call_details):
        table.create(op.get_bind(), checkfirst=True)
