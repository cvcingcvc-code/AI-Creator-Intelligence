"""Read short, dated metadata from specific publishers' public Markdown files.

All directories and branches come from the server catalogue. Links, code, images and
download URLs from the directory response are never fetched.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone

from catalog import JOURNALS
from channels import Entry, clean, date_of
from webread import ReadError, article_url

_FILENAME = re.compile(r"((?:20)?[0-9]{2}-[01][0-9]-[0-3][0-9])-[A-Za-z0-9_-][A-Za-z0-9._-]{1,180}\.mdx?")
_FIELDS = {"title", "summary", "description", "date", "author", "draft", "hidden", "published", "publishDate"}


def file_date(name):
    if not isinstance(name, str) or ".." in name:
        return None
    m = _FILENAME.fullmatch(name)
    if not m:
        return None
    return date_of(("20" if len(m[1]) == 8 else "") + m[1])


def fields(raw):
    # Parse the few supported scalar fields. Never execute MDX, YAML tags, code or templates.
    text = raw[:24_000].decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return {}, ""
    head, sep, body = text[4:].partition("\n---\n")
    if not sep:
        return {}, ""
    parsed = {}
    for item in re.split(r"\n(?=[A-Za-z][A-Za-z0-9_-]*:)", head):
        key, sep, value = item.partition(":")
        if not sep or key not in _FIELDS:
            continue
        value = value.strip()
        if value[:1] in ("|", ">"):
            value = value.partition("\n")[2].strip()
        if len(value) > 1 and value.startswith(("'", '"')) and value[0] == value[-1]:
            value = value[1:-1].replace("''", "'").replace('\\"', '"')
        parsed[key] = clean(value, 350)
    return parsed, body.strip()


def links(body):
    # Keep only direct public citations. Do not turn tracking or social links into references.
    result = []
    for raw in re.findall(r"(?<!!)\]\((https://[^\s)<>]{1,512})\)", body):
        try:
            uri = article_url(raw)
        except ValueError:
            continue
        if "?" in uri or not re.match(
            r"^https://(?:github\.com|arxiv\.org|huggingface\.co|aclanthology\.org|doi\.org|openai\.com|www\.anthropic\.com|blog\.google|deepmind\.google|www\.nvidia\.com|developers\.cloudflare\.com|docs\.vllm\.ai)/",
            uri,
        ):
            continue
        if uri not in result:
            result.append(uri)
        if len(result) == 4:
            break
    return result


def published_date(stamp):
    if day := date_of(stamp):
        return day
    try:
        value = datetime.fromisoformat(stamp)
        if value.tzinfo:
            return value.isoformat(timespec="seconds")
    except (ValueError, TypeError):
        pass
    return None


def post(spec, name, raw):
    day = file_date(name)
    if not day or day > date.today().isoformat():
        return None
    data, body = fields(raw)
    title = data.get("title", "")
    if len(title) < 5 or title.lower().strip(" .") in ("not much happened today", "no news", "test"):
        return None
    if any(data.get(k, "").lower() in ("true", "yes", "1") for k in ("hidden", "draft")):
        return None
    if data.get("published", "").lower() in ("false", "no", "0"):
        return None
    desc = data.get("summary") or data.get("description") or ""
    stamp = data.get("date") or data.get("publishDate") or ""
    when = published_date(stamp)
    if stamp and not when:
        return None
    if when and when[:10] > date.today().isoformat():
        return None
    if when and len(when) > 10 and datetime.fromisoformat(when) > datetime.now(timezone.utc):
        return None
    meta = dict(citations=links(body), byline=data.get("author", "")[:150])
    if not when:
        meta.update(time_hint=day, time_label="文件标注日期")
    if spec.attribution == "聚合线索":
        meta.update(time_hint=when or day, time_label="日报收录日期")
        when = None
    return Entry(title, spec.browse + name, when, desc, meta=meta)


def journal(source, doc, reader):
    spec = JOURNALS[source.name]
    records = json.loads(doc.content)
    if not isinstance(records, list) or doc.url != spec.index:
        raise ReadError("parse", "无法核对文章目录")
    files = {}
    for record in records:
        if not isinstance(record, dict) or record.get("type") != "file":
            continue
        name = record.get("name")
        day = file_date(name)
        if not day or day > date.today().isoformat() or record.get("path") != spec.directory + "/" + name:
            continue
        if not isinstance(record.get("size"), int) or not 0 < record["size"] <= 480000:
            continue
        files[name] = day
    count = 0
    for name in sorted(files, key=lambda n: (files[n], n), reverse=True)[:6]:
        try:
            raw = reader.get(spec.raw + name, limit=480000).content
        except ReadError as e:
            if e.code in ("not_found", "size"):
                continue
            raise
        result = post(spec, name, raw)
        if result:
            yield result
            count += 1
            if count == 4:
                return


def check(ref, read):
    spec = JOURNALS.get(ref["name"])
    if not spec or not ref["url"].startswith(spec.browse):
        return "来源文件不在登记范围内", False
    name = ref["url"][len(spec.browse) :]
    if not file_date(name):
        return "来源文件名称需人工复核", False
    entry = post(spec, name, read(spec.raw + name))
    if not entry or entry.title != ref["title"]:
        return "文件题名未匹配或文件已变动", False
    if not same_instant(
        entry.published or entry.meta.get("time_hint"), ref.get("published") or ref.get("time_hint")
    ):
        return "文件题名匹配，标注时间已变化", False
    if ref.get("byline") and ref["byline"] != entry.meta.get("byline"):
        return "原有署名已变动，请重新查看文件", False
    if spec.attribution == "聚合线索":
        return "已核对日报题名和收录时间，原始报道仍需查证", False
    if ref.get("excerpt") and ref["excerpt"] != entry.summary:
        return "文件题名匹配，摘要已变化，需重新采集", False
    stamp = "发布日期" if entry.published else "文件标注日期"
    return "官方文件题名与" + stamp + "一致（同源），效果待验证", True


def same_instant(left, right):
    if not left or not right or (len(left) == 10) != (len(right) == 10):
        return False
    try:
        return datetime.fromisoformat(left) == datetime.fromisoformat(right)
    except (ValueError, TypeError):
        return False
