"""Preserve the actual current gallery without pretending to recover older artwork."""

from alembic import op

import db as d

revision = "007"
down_revision = "006"


def upgrade():
    c = op.get_bind()
    d.editions.create(c, checkfirst=True)
    watermark = d.config(c)["watermark"]
    for aid, rev in c.execute(d.sa.select(d.articles.c.id, d.articles.c.rev)):
        if not rev or d.one(c, d.editions, article=aid, rev=rev):
            continue
        assets = d.rows(c, d.assets, d.assets.c.article == aid, d.assets.c.position)
        for item in assets:
            bg = d.one(c, d.backgrounds, asset=item["id"])
            item["_background"] = bg["filename"] if bg else None
        d.add(
            c,
            d.editions,
            article=aid,
            rev=rev,
            purpose="升级时的当前版本",
            watermark=watermark,
            assets=assets,
        )
