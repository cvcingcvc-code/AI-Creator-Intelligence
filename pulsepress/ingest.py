"""Save independently attributed observations and one searchable item per logical URL."""

import re
from collections import defaultdict
from datetime import datetime
from functools import lru_cache

import sqlalchemy as sa

import activity
import db as d
from catalog import ORIGINAL_FEEDS, PROJECT_FIELDS, describe, lead_source
from channels import Entry
from correlate import Index, Match, digest, make_features, norm
from webread import article_url


def timestamp(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if len(value.strip()) == 10:
            return dt.date().isoformat()
        if dt.tzinfo is not None:
            return dt.astimezone(d.TZ).isoformat(timespec="seconds")
    except (ValueError, OverflowError):
        pass
    return None


@lru_cache(maxsize=1024)
def term_rx(term):
    # Do not turn 'storage' into RAG or 'search' in 'research' into a topic.
    if term.isascii():
        plural = "s?" if term.isalpha() and len(term) > 2 and not term.endswith("s") else ""
        return re.compile(r"(?<![a-z])" + re.escape(term) + plural + r"(?![a-z])")
    return re.compile(re.escape(term))


def classify(text, industries):
    value = norm(text)
    matches = {}
    for i in industries:
        found = [
            w.replace("~", " ") for w in i["terms"] if w and term_rx(norm(w).replace("~", " ")).search(value)
        ]
        if found:
            matches[i["name"]] = found
    labels = sorted(matches, key=lambda k: -len(matches[k]))
    return labels or ["人工智能基础知识"], list(dict.fromkeys(w for k in labels for w in matches[k]))[:12]


def meta_for(spec, title, meta=None):
    m = dict(meta or {})
    if spec.kind in ("github", "atom", "npm", "crates", "pypi") and title.startswith(spec.name + " 发布 "):
        m.setdefault("version", title.removeprefix(spec.name + " 发布 "))
    if spec.kind == "github":
        m.setdefault("metric", "GitHub 版本表态数")
    return m


def backfill(c):
    # v0.1 had URL and legacy fingerprints but no feature or observation rows.
    q = (
        sa.select(d.raw)
        .outerjoin(d.features, d.features.c.item == d.raw.c.id)
        .where(d.features.c.item.is_(None))
    )
    sources = {s["id"]: describe(s) for s in d.rows(c, d.sources)}
    for row in c.execute(q).mappings().all():
        spec = sources[row["source"]]
        meta = meta_for(spec, row["title"])
        f = make_features(spec.name, row["title"], row["url"], row["summary"], meta)
        d.add(c, d.features, item=row["id"], **f)
        if not d.one(c, d.observations, source=row["source"], url=row["url"]):
            d.add(
                c,
                d.observations,
                item=row["id"],
                source=row["source"],
                url=row["url"],
                title=row["title"],
                summary=row["summary"],
                published=row["published"],
                owner=spec.owner,
                channel=spec.attribution,
                updated=row["created"],
                details=meta | dict(match="legacy", reason="旧版已归档", heat=row["heat"]),
            )


class Store:
    def __init__(self, c, blocked):
        self.c = c
        self.blocked = blocked
        self.industries = d.rows(c, d.industries, order=d.industries.c.id)
        self.index = Index()
        self.by_url = {}
        self.by_evidence = {}
        self.features = {}
        self.event_sources = defaultdict(dict)
        self.keys = set()
        self.fingerprints = set()
        q = (
            sa.select(
                d.raw.c.id,
                d.raw.c.url,
                d.raw.c.source,
                d.raw.c.event,
                d.raw.c.published,
                d.raw.c.created,
                d.raw.c.title_key,
                d.raw.c.fingerprint,
                d.features.c.identity,
                d.features.c.text_key,
                d.features.c.body_key,
                d.features.c.cues,
            )
            .join(d.features, d.features.c.item == d.raw.c.id)
            .order_by(d.raw.c.id)
        )
        for row in c.execute(q).mappings():
            f = {k: row[k] for k in ("identity", "text_key", "body_key", "cues")}
            self._index(
                row["event"],
                f,
                row["published"] or f["cues"].get("time_hint"),
                row["id"],
                row["source"],
                row["url"],
                row["title_key"],
                row["fingerprint"],
            )
        o = d.observations.c
        for row in c.execute(
            sa.select(
                o.id, o.item, o.source, o.url, d.raw.c.event, d.raw.c.source.label("first_source")
            ).join(d.raw, d.raw.c.id == o.item)
        ).mappings():
            self.by_evidence[(row["source"], row["url"])] = row["id"]
            self.by_url[row["url"]] = (row["item"], row["event"], row["first_source"])

    def _index(self, event, f, when, item, source, url, title_key, fingerprint):
        self.index.add(event, f, when)
        self.features[item] = f
        self.by_url[url] = (item, event, source)
        self.event_sources[event][source] = item
        self.keys.add(title_key)
        self.fingerprints.add(fingerprint)

    def accept(self, source, value, route):
        entry = value if isinstance(value, Entry) else Entry(*value)
        if not entry.title or not entry.url:
            return None
        spec = describe(source)
        title = entry.title[:350].strip()
        summary = (entry.summary or "")[:350]
        text = title + " " + summary
        if any(w in text.casefold() for w in self.blocked):
            return None
        try:
            url = article_url(entry.url)
        except (ValueError, TypeError):
            return None
        # Dropping the line anchor would silently collapse independent notices into
        # one URL. Fail this feed visibly if the pinned path is no longer recognized.
        if spec.kind == "bulletin" and (url != entry.url or "#L" not in url):
            raise ValueError("公告行号与登记路径不符")
        published = timestamp(entry.published)
        meta = meta_for(spec, title, entry.meta)
        if (
            spec.attribution in ("聚合线索", "论文导读", "论文索引", "行业周刊")
            and lead_source(meta) in ORIGINAL_FEEDS
        ):
            meta["related_to"] = lead_source(meta)
        field = PROJECT_FIELDS.get(spec.name) if spec.kind in {"bulletin", "atom", "github"} else None
        if field and any(i["name"] == field for i in self.industries):
            meta["project_field"] = field
        hint = timestamp(meta.get("time_hint"))
        if hint:
            meta["time_hint"] = hint
        else:
            meta.pop("time_hint", None)
        heat = entry.heat if type(entry.heat) is int and 0 <= entry.heat < 2**31 else None
        sid = source["id"]
        f = make_features(spec.name, title, url, summary, meta)
        if not f["text_key"]:
            return None
        when = published or hint
        if hint:
            f["cues"]["time_hint"] = hint
        added = False
        if url in self.by_url:
            item, event, first_source = self.by_url[url]
            match = Match(event, "url", 1, "相同原始链接")
            if first_source == sid:
                # Fill identifiers that older adapters omitted. Never replace a known
                # identity or merge archived events on the strength of a new field.
                old = self.features[item]
                if (
                    spec.kind == "acl"
                    and f["identity"].startswith("doi:")
                    and not old["identity"]
                    and old["text_key"] == f["text_key"]
                    and f["identity"] not in self.index.by_id
                ):
                    self.c.execute(
                        d.features.update().where(d.features.c.item == item).values(identity=f["identity"])
                    )
                    old["identity"] = f["identity"]
                    self.index.by_id[f["identity"]] = event
                if heat is not None:
                    d.edit(self.c, d.raw, item, heat=heat)
        else:
            match = self.index.match(f, when)
            event = match and match.event
            # A translated edition or a moved copy from the same channel stays available
            # as an observation, not another independent story.
            item = self.event_sources[event].get(sid) if event else None
            if item and spec.kind == "bulletin" and match.kind == "identifier":
                # Keep the original, immutable line links for an unchanged bilingual notice.
                # A README commit can move every line while adding just one actual update.
                prior = d.rows(
                    self.c,
                    d.observations,
                    sa.and_(d.observations.c.source == sid, d.observations.c.item == item),
                )

                def edition(data):
                    link = data.get("parallel") or data.get("parallel_warning") or {}
                    return link.get("title"), link.get("warning")

                for earlier in prior:
                    if earlier["details"].get("series_id") == f["identity"] and edition(
                        earlier["details"]
                    ) == edition(meta):
                        return dict(added=False, url=earlier["url"], published=published, hint=hint)
            if item and match.kind in {"identifier", "title", "syndication"}:
                self.by_url[url] = (item, event, sid)
            else:
                tags, terms = classify(
                    text + (" github" if spec.kind in ("github", "atom") else ""), self.industries
                )
                if meta.get("project_field"):
                    # Remove only the generic no-match fallback.
                    tags = list(dict.fromkeys([field, *(tags if terms else [])]))
                if not event:
                    event = d.add(
                        self.c,
                        d.events,
                        title=title,
                        signature=digest(f["text_key"] + "|" + url),
                        tags=tags,
                        updated=when or d.now(),
                    )
                    match = Match(event, "new", 1, "首次收录")
                key = digest(f["text_key"])
                fingerprint = digest(f["identity"] or f["body_key"] or f["text_key"])
                if key in self.keys:
                    key = digest(key + "|" + url)
                if fingerprint in self.fingerprints:
                    fingerprint = digest(fingerprint + "|" + url)
                item = d.add(
                    self.c,
                    d.raw,
                    title=title,
                    url=url,
                    source=sid,
                    published=published,
                    summary=summary,
                    tags=tags,
                    terms=terms,
                    trust=spec.trust,
                    heat=heat,
                    event=event,
                    status="已采集",
                    title_key=key,
                    fingerprint=fingerprint,
                )
                d.add(self.c, d.links, event=event, item=item)
                d.add(self.c, d.features, item=item, **f)
                self._index(event, f, when, item, sid, url, key, fingerprint)
                added = True
        details = meta | dict(
            heat=heat, match=match.kind, reason=match.reason, similarity=match.score, route=route
        )
        key = (sid, url)
        if existing := self.by_evidence.get(key):
            old = d.one(self.c, d.observations, id=existing)
            # Keep the initial merge explanation even when re-fetching a known URL.
            for k in ("match", "reason", "similarity"):
                if k in old["details"]:
                    details[k] = old["details"][k]
            d.edit(
                self.c,
                d.observations,
                existing,
                updated=d.now(),
                summary=summary,
                title=title,
                published=published or old["published"],
                details=details,
            )
        else:
            self.by_evidence[key] = d.add(
                self.c,
                d.observations,
                source=sid,
                item=item,
                url=url,
                title=title,
                summary=summary,
                published=published,
                updated=d.now(),
                owner=spec.owner,
                channel=spec.attribution,
                details=details,
            )
        point = activity.measurement(spec, url, details)
        if point:
            point["observation"] = self.by_evidence[key]
        return dict(added=added, url=url, published=published, hint=hint, point=point)
