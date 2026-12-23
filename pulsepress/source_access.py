"""Latest primary vs. alternate outcomes for the original public subscriptions.

Read existing checks only. Explicit proxy refusal is the only signal used for
the optional host list. No secrets, custom destinations or source content.
"""

from urllib.parse import urlsplit

import collection_history as history
import db as d
from catalog import PROVIDER_FEEDS
from webread import REDIRECTS


def registered(spec):
    roots = {urlsplit(u).hostname for u in (spec.url, *spec.alternatives)}
    return roots.union(*(REDIRECTS.get(h, set()) for h in roots))


def outcome(spec, check):
    if not check:
        return None
    details = check.get("details") or {}
    fallback = bool(details.get("fallback"))
    good = history.available(check)
    first = details.get("primary") or {}
    code = first.get("code") or ("unknown" if fallback else check["code"])
    valid = registered(spec)
    attempts = [a for a in details.get("attempts", []) if a.get("host") in valid]
    denied = sorted(
        {a["host"] for a in attempts if a.get("error") == "proxy_denied" and a.get("http") == 403}
    )
    http = first.get("http") if fallback else check.get("status_code")
    if not http and fallback and attempts and attempts[0].get("error") == code:
        http = attempts[0].get("http")
    problem, advice = history.EXPLANATIONS.get(code, ("尚无主地址结果", "请发起原有订阅复测。"))
    if good and not fallback:
        problem = "主地址未变化" if code == "unchanged" else "主地址有数据"
        advice = "服务器返回未变化，沿用此前条目。" if code == "unchanged" else ""
    return dict(
        at=check["created"],
        label=problem,
        advice=advice,
        code=code,
        http=http,
        direct=good and not fallback,
        backup=good and fallback,
        qualified=check["qualified"] if good else 0,
        denied=denied,
        alternate_host=check["host"] if fallback and check.get("host") in valid else None,
        alternate_code=check["code"] if fallback else None,
        alternate_label=history.EXPLANATIONS.get(check["code"], (None,))[0] if fallback else None,
        alternate_http=check.get("status_code") if fallback else None,
    )


def report(c):
    sources = {
        s["url"]: s for s in d.rows(c, d.sources, d.sources.c.url.in_([s.url for s in PROVIDER_FEEDS]))
    }
    items = []
    for spec in PROVIDER_FEEDS:
        source = sources.get(spec.url)
        if not source:
            continue
        # ix_source_checks_source_id avoids reading an entire long-lived history.
        checks = d.rows(
            c, d.source_checks, d.source_checks.c.source == source["id"], d.source_checks.c.id.desc(), 2
        )
        recent = [outcome(spec, r) for r in checks]
        latest = recent[0] if recent else None
        prior = recent[1] if len(recent) > 1 else None
        enabled = source["enabled"]
        recovered = bool(
            enabled
            and latest
            and latest["direct"]
            and latest["code"] == "ok"
            and latest["http"] == 200
            and prior
            and not prior["direct"]
            and prior["code"] not in {"retry_after", "unknown"}
        )
        items.append(
            dict(
                id=source["id"],
                name=spec.name,
                enabled=enabled,
                host=urlsplit(spec.url).hostname,
                latest=latest,
                previous=prior,
                recovered=recovered,
            )
        )
    enabled = [i for i in items if i["enabled"]]
    current = [i["latest"] for i in enabled if i["latest"]]
    direct = sum(r["direct"] for r in current)
    backup = sum(r["backup"] for r in current)
    return dict(
        enabled=len(enabled),
        checked=len(current),
        direct=direct,
        backup=backup,
        no_data=len(current) - direct - backup,
        recovered=sum(i["recovered"] for i in enabled),
        proxy_hosts=sorted({h for r in current for h in r["denied"]}),
        items=items,
    )
