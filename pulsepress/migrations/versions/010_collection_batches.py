"""Summarize older checks without changing them or guessing a task ID or start time."""

import sqlalchemy as sa
from alembic import op

import collection_history as ch
import db as d

revision = "010"
down_revision = "009"


def upgrade():
    c = op.get_bind()
    d.batches.create(c, checkfirst=True)
    t = d.source_checks.c
    groups = c.execute(
        sa.select(t.batch, sa.func.count(), sa.func.max(t.created))
        .where(t.batch.is_not(None))
        .group_by(t.batch)
        .order_by(sa.func.min(t.id))
    ).all()
    for batch, count, finished in groups:
        if not d.one(c, d.batches, batch=batch):
            ch.save(c, batch, ch.LEGACY if count > 1 else "历史单源", None, finished=finished)
