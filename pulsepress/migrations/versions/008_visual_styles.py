"""Older galleries without a style continue to use their original renderer."""

from alembic import op

import db as d

revision = "008"
down_revision = "007"


def upgrade():
    d.visual_styles.create(op.get_bind(), checkfirst=True)
