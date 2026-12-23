from alembic import op

import db

revision = "002"
down_revision = "001"


def upgrade():
    for table in (db.vectors, db.backgrounds):
        table.create(op.get_bind(), checkfirst=True)
