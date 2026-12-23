"""PulsePress local store. All display dates and job slots use Asia/Shanghai."""

import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env", override=False)
DATA = Path(os.getenv("PULSE_DATA") or ROOT / "data").resolve()
DATA.mkdir(parents=True, exist_ok=True)
TZ = ZoneInfo("Asia/Shanghai")


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


engine = sa.create_engine(os.getenv("PULSE_DATABASE_URL") or f"sqlite:///{DATA / 'pulse.db'}")


@sa.event.listens_for(engine, "connect")
def configure(connection, _):
    if engine.dialect.name == "sqlite":
        connection.execute("PRAGMA busy_timeout=20000")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")


meta = sa.MetaData()


def table(name, fields, *unique):
    cols = [
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("created", sa.String(40), default=now, nullable=False),
    ]
    for item in fields.split():
        key, _, kind = item.partition(":")
        types = dict(i=sa.Integer, f=sa.Float, j=sa.JSON, b=sa.Boolean)
        if kind.startswith("@"):
            cols.append(sa.Column(key, sa.Integer, sa.ForeignKey(kind[1:] + ".id"), index=True))
        else:
            cols.append(sa.Column(key, types.get(kind, sa.Text)))
    return sa.Table(name, meta, *cols, *(sa.UniqueConstraint(*u.split()) for u in unique))


sources = table("sources", "name url kind trust:i enabled:b status checked error count:i", "url")
keywords = table("keywords", "kind word", "kind word")
industries = table("industries", "name terms:j", "name")
events = table("events", "title signature tags:j analysis:j updated parent:@events", "signature")
raw = table(
    "raw_items",
    "title url source:@sources published summary tags:j terms:j trust:i heat:i event:@events status title_key fingerprint",
    "url",
    "title_key",
    "fingerprint",
)
links = table("event_sources", "event:@events item:@raw_items", "event item")
topics = table("topics", "event:@events angle score:i stage", "event")
scores = table("topic_scores", "topic:@topics parts:j total:i")
notes = table("research_notes", "topic:@topics evidence:j status findings:j updated", "topic")
cards = table("knowledge_cards", "topic:@topics concept explanation sample caution", "topic")
articles = table(
    "articles",
    "topic:@topics platform title titles:j intro body tags comment state fact_check review:j updated rev:i",
    "topic platform",
)
versions = table("article_versions", "article:@articles rev:i snapshot:j", "article rev")
assets = table("visual_assets", "article:@articles position:i kind heading content template accent updated")
drafts = table("drafts", "article:@articles rev:i status updated", "article")
distribution = table(
    "distribution_jobs",
    "article:@articles rev:i channel status error remote_id updated",
    "article rev channel",
)
published = table("publish_records", "article:@articles url rev:i", "article", "url")
performance = table("performance", "article:@articles metrics:j")
styles = table("style_profiles", "name content prefs:j")
runs = table("agent_runs", "kind params:j slot status step:i attempts:i log:j error updated cancel:b", "slot")
usage = table("model_usage", "role model tokens:i cost:f status")
feedback = table("feedback", "article:@articles rating:i reason")
settings = table("settings", "name value:j", "name")
history = table("setting_history", "value:j")
logs = table("reviews_daily", "day result:j", "day")


def rows(c, t, where=None, order=None, limit=None):
    q = sa.select(t)
    if where is not None:
        q = q.where(where)
    if order is not None:
        q = q.order_by(order)
    if limit is not None:
        q = q.limit(limit)
    return [dict(r) for r in c.execute(q).mappings()]


def one(c, t, **filters):
    return next(
        iter(rows(c, t, sa.and_(sa.true(), *(t.c[k] == v for k, v in filters.items())), limit=1)), None
    )


def add(c, t, **data):
    return c.execute(t.insert().values(**data)).inserted_primary_key[0]


def edit(c, t, key, **data):
    c.execute(t.update().where(t.c.id == key).values(**data))


def put(c, t, keys, **data):
    existing = one(c, t, **keys)
    if existing:
        edit(c, t, existing["id"], **data)
        return existing["id"]
    return add(c, t, **keys, **data)


DEFAULT = dict(
    mode="半自动",
    paused=False,
    interval=120,
    catch_up=True,
    backup_time="03:15",
    times=["06:30", "07:00", "07:30", "08:00", "08:30", "21:00"],
    limits=[20, 10, 5, 2, 3],
    weights=[15, 15, 15, 15, 15, 10, 10, 5],
    minimum=45,
    language="全部",
    region="全球",
    watermark="小北的AI实验室",
    prompt="像朋友聊天，用具体生活场景讲清技术，不虚构经历。",
    writing_mode="自动",
    tokens=0,
    budget=0.0,
)


def config(c):
    return DEFAULT | (one(c, settings, name="config") or {}).get("value", {})


def init():
    from alembic import command
    from alembic.config import Config

    from collector import seed

    cfg = Config()
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    with engine.begin() as c:
        cfg.attributes["connection"] = c
        command.upgrade(cfg, "head")
        seed(c)


vectors = table("article_vectors", "article:@articles rev:i model embedding:j", "article rev model")
backgrounds = table("backgrounds", "asset:@visual_assets filename", "asset")

# A check is one retrieval attempt, not a claim that every publisher is independent.
source_checks = table(
    "source_checks",
    "source:@sources batch state code reason host status_code:i ms:i parsed:i qualified:i added:i repeated:i details:j",
)
observations = table(
    "item_observations",
    "item:@raw_items source:@sources url title summary published updated owner channel details:j",
    "source url",
)
features = table(
    "item_features",
    "item:@raw_items identity text_key body_key cues:j",
    "item",
)
sa.Index("ix_source_checks_batch", source_checks.c.batch)
sa.Index("ix_source_checks_source_id", source_checks.c.source, source_checks.c.id)
sa.Index("ix_features_identity", features.c.identity)
sa.Index("ix_features_text", features.c.text_key)
sa.Index("ix_features_body", features.c.body_key)

model_checks = table(
    "model_checks",
    "role slot provider host model signature state detail status_code:i ms:i visible:i matches:j",
)
call_details = table(
    "model_calls",
    "usage:@model_usage provider host signature reserved:i amount:f actual:i outcome error ms:i",
    "usage",
)
sa.Index("ix_model_checks_endpoint", model_checks.c.signature, model_checks.c.id)
sa.Index("ix_model_calls_endpoint", call_details.c.signature, call_details.c.id)

# Outbound work is at most once per automatic operation, including across worker restarts.
model_requests = table("model_requests", "key usage:@model_usage", "key", "usage")
origins = table(
    "article_origins",
    "article:@articles rev:i method recipe context:j note:j checks:j usage:@model_usage",
    "article rev",
)
review_runs = table("review_runs", "article:@articles rev:i checks:j result:j usage:@model_usage")
sa.Index("ix_review_runs_revision", review_runs.c.article, review_runs.c.rev, review_runs.c.id)

# Immutable human annotations. A new version never inherits a confirmation.
fact_log = table(
    "fact_decisions",
    "article:@articles rev:i claim location label excerpt outcome reason link extra:j",
)
sa.Index("ix_fact_decisions_revision", fact_log.c.article, fact_log.c.rev, fact_log.c.id)

# Visual parameters and optional local artwork references, never embedded binary files.
editions = table(
    "visual_versions", "article:@articles rev:i purpose source_rev:i watermark assets:j", "article rev"
)

visual_styles = table("visual_styles", "asset:@visual_assets theme motif", "asset")

# Private originals are versioned separately from approved, per-channel writing preferences.
style_versions = table("style_versions", "profile:@style_profiles rev:i snapshot:j action", "profile rev")
style_rules = table("style_rules", "platform rev:i choices:j action", "platform rev")

# Full scans and partial retests have different denominators. No private URLs in job summaries.
batches = table("collection_batches", "batch scope job:@agent_runs started finished summary:j", "batch")
sa.Index("ix_batches_scope_id", batches.c.scope, batches.c.id)

# Append only. An empty choice records the return to automatic selection.
angle_history = table(
    "topic_angles",
    "topic:@topics lesson concept field anchor reference:@item_observations fingerprint",
)
sa.Index("ix_topic_angle_history", angle_history.c.topic, angle_history.c.id)

# Each point is tied to both a source response and the exact platform object.
# Never manufacture a baseline by copying an earlier raw_items.heat.
activity_samples = table(
    "activity_samples",
    "check_id:@source_checks observation:@item_observations kind target url value:i breakdown:j comments:i",
    "check_id target",
)
sa.Index("ix_activity_window", activity_samples.c.kind, activity_samples.c.created)
sa.Index(
    "ix_activity_series",
    activity_samples.c.observation,
    activity_samples.c.target,
    activity_samples.c.created,
)
