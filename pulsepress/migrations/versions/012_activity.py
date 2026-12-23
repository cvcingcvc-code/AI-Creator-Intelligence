"""Start interaction time series from verifiable observations only."""

from alembic import op

import db as d

revision = "012"
down_revision = "011"


def upgrade():
    d.activity_samples.create(op.get_bind(), checkfirst=True)
