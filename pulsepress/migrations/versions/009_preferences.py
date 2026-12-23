"""Keep existing style profiles unchanged until an editor first revises one."""

from alembic import op

import db as d

revision = "009"
down_revision = "008"


def upgrade():
    for t in (d.style_versions, d.style_rules):
        t.create(op.get_bind(), checkfirst=True)
