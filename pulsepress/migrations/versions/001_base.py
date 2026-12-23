from alembic import op

from db import meta

revision = "001"
down_revision = None


def upgrade():
    bind = op.get_bind()
    meta.create_all(
        bind, tables=[t for t in meta.sorted_tables if t.name not in ("backgrounds", "article_vectors")]
    )
    if bind.dialect.name == "sqlite":
        op.execute("CREATE VIRTUAL TABLE library USING fts5(title, body, tokenize='trigram')")
        for name, operation, sql in [
            ("ins", "INSERT", "INSERT INTO library(rowid,title,body) VALUES(new.id,new.title,new.body)"),
            ("del", "DELETE", "DELETE FROM library WHERE rowid=old.id"),
            ("upd", "UPDATE", "UPDATE library SET title=new.title, body=new.body WHERE rowid=new.id"),
        ]:
            op.execute(f"CREATE TRIGGER library_{name} AFTER {operation} ON articles BEGIN {sql}; END")
