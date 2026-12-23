"""Preserve editorial choices without assigning a choice to historical articles."""

from alembic import op

import db as d

revision = "011"
down_revision = "010"


def upgrade():
    d.angle_history.create(op.get_bind(), checkfirst=True)
