"""Audit trail for version-specific human fact checks and objections."""

from alembic import op

import db

revision = "006"
down_revision = "005"


def upgrade():
    db.fact_log.create(op.get_bind(), checkfirst=True)
