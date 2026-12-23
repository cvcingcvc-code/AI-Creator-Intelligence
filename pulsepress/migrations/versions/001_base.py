from alembic import op

from db import meta

revision = "001"
down_revision = None


def upgrade():
    bind = op.get_bind()
    initial = """sources keywords industries events raw_items event_sources topics topic_scores
    research_notes knowledge_cards articles article_versions visual_assets drafts distribution_jobs
    publish_records performance style_profiles agent_runs model_usage feedback settings setting_history
    reviews_daily""".split()
    meta.create_all(bind, tables=[meta.tables[name] for name in initial])
    if bind.dialect.name == "sqlite":
        op.execute("CREATE VIRTUAL TABLE library USING fts5(title, body, tokenize='trigram')")
        for name, operation, sql in [
            ("ins", "INSERT", "INSERT INTO library(rowid,title,body) VALUES(new.id,new.title,new.body)"),
            ("del", "DELETE", "DELETE FROM library WHERE rowid=old.id"),
            ("upd", "UPDATE", "UPDATE library SET title=new.title, body=new.body WHERE rowid=new.id"),
        ]:
            op.execute(f"CREATE TRIGGER library_{name} AFTER {operation} ON articles BEGIN {sql}; END")
