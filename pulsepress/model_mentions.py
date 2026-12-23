"""Compare explicit model designations across projects without merging events or inferring performance."""

import re
from collections import defaultdict
from datetime import date
from difflib import SequenceMatcher
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

import editions
from catalog import CATALOG
from correlate import release_info, text_key
from webread import ReadError

SOURCES = {s.name: s for s in CATALOG.values() if s.kind in {"github", "atom", "bulletin"}}
DAYS = 45
MAX_OTHERS = 2
BOUNDARY = (
    "仅核对两份项目材料是否都写到此型号。项目、功能和使用条件各自独立，不能据此判断兼容性、效果或发布时间。"
)

# Keep named variants distinct. Avoid equating e.g. a family, a particular size, and an adapter.
MODEL = re.compile(
    r"(?<![a-z0-9_.-])(?:"
    r"(?:claude[ -])?(?:opus|sonnet|haiku)[ -]\d{1,2}[.-]\d{1,2}"
    r"|qwen[ -]?\d{1,2}(?:\.\d{1,2})?(?:[ -](?:vl|omni|coder))?[ -]\d{1,4}b(?:[ -]a\d{1,3}b)?"
    r"|mistral[ -](?:large|small|medium)[ -]\d{1,2}(?:\.\d{1,2})?"
    r"|kimi[ -]k\d{1,2}(?:\.\d{1,2})?(?:[ -](?:pro|thinking|instruct))?"
    r"|minimax[ -]m\d{1,2}(?:\.\d{1,2})?(?:[ -](?:flash|pro|highspeed))?"
    r"|minicpm[ -](?:v|o|ocr)[ -]\d{1,2}\.\d{1,2}"
    r"|deepseek[ -][vr]\d{1,2}(?:\.\d{1,2})?(?:[ -](?:flash|pro|lite|base))?"
    r"|glm[ -]\d{1,2}\.\d{1,2}(?:[ -](?:flash|air|turbo))?"
    r"|(?:gpt|gemini)[ -]\d{1,2}\.\d{1,2}(?:[ -](?:mini|nano|pro|flash|lite))?"
    r")(?![a-z0-9_]|[.-][a-z0-9]|\s+(?:pro|lite|turbo|nano|flash|mini|coder|thinking|instruct|preview|base|distill|vision|chat|exp|air|highspeed|a\d{1,3}b|vl|omni|ocr|fp\d+|int\d+|latest)\b)",
    re.ASCII | re.I,
)
FAMILY = re.compile(r"^(?:opus|sonnet|haiku)\b", re.I)
CLAUDE = re.compile(r"\b(?:claude|anthropic)\b", re.I | re.ASCII)


def mentions(text):
    found = {}
    for m in MODEL.finditer(text):
        name = m[0]
        if FAMILY.match(name) and not CLAUDE.search(text[max(0, m.start() - 90) : m.end()]):
            continue
        key = name.lower().removeprefix("claude-").removeprefix("claude ")
        if FAMILY.match(key):
            key = re.sub(r"(?<=\d)-(?=\d)", ".", key)
        key = re.sub("[ -]+", "-", key)
        key = re.sub(r"^qwen-(?=\d)", "qwen", key)
        found.setdefault(key, m)
    return found


def source_date(ref):
    spec = SOURCES.get(ref["name"])
    if (
        not spec
        or ref["owner"] != spec.owner
        or ref["channel"] != spec.attribution
        or ref["kind"] != spec.kind
        or not ref["original"]
        or ref.get("parallel_warning")
        or ref.get("match") == "syndication"
        or release_info(ref)
    ):
        return None
    url = urlsplit(ref["url"])
    if (url.scheme, url.netloc) != ("https", "github.com"):
        return None
    if spec.kind == "bulletin":
        if not editions.revision(ref):
            return None
        stamp = ref.get("time_hint")
    else:
        version = ref.get("version")
        if (
            not version
            or url.query
            or url.fragment
            or unquote(url.path) != "/" + spec.project + "/releases/tag/" + version
            or any(p in {"", ".", ".."} for p in version.split("/"))
            or "\\" in version
        ):
            return None
        stamp = ref.get("published") or (
            ref.get("time_hint") if ref.get("time_label") == "条目更新时间" else None
        )
    try:
        return date.fromisoformat((stamp or "")[:10])
    except ValueError:
        return None


def separate(a, b):
    if a["owner"] == b["owner"] or a["name"] == b["name"]:
        return False

    def links(ref):
        return {r for r in (ref["url"], ref.get("via"), *(ref.get("citations") or [])) if r}

    if links(a) & links(b):
        return False
    left, right = (text_key(r["excerpt"])[:460] for r in (a, b))
    if not left or not right or left == right:
        return False
    if left in right or right in left:
        return False
    matcher = SequenceMatcher(None, left, right, autojunk=False)
    if matcher.real_quick_ratio() >= 0.82 and matcher.quick_ratio() >= 0.82 and matcher.ratio() >= 0.82:
        return False
    return True


def peers(grouped, today):
    """Build short-lived pointers from public, registered release snippets. No network."""
    index = defaultdict(list)
    for eid, refs in grouped.items():
        ref = refs[0]
        stamp = source_date(ref)
        if not stamp or stamp > today:
            continue
        for key, m in mentions(ref["excerpt"]).items():
            index[key].append((stamp, eid, ref, m[0]))
    by_event = defaultdict(dict)
    for key, rows in index.items():
        rows.sort(key=lambda v: (v[0], v[1]))
        for pos, (stamp, eid, ref, label) in enumerate(rows):
            for j in range(pos - 1, -1, -1):
                when, other, target, term = rows[j]
                gap = (stamp - when).days
                if gap > DAYS:
                    break
                if not separate(ref, target):
                    continue
                for own, peer, dest, tag in ((eid, other, target, label), (other, eid, ref, term)):
                    entry = by_event[own].setdefault(
                        peer,
                        dict(
                            event=peer,
                            reference=dest["id"],
                            name=dest["name"],
                            owner=dest["owner"],
                            gap=gap,
                            models={},
                        ),
                    )
                    entry["models"][key] = tag
    links = {}
    for eid, others in by_event.items():
        seen = set()
        selected = []
        for hit in sorted(others.values(), key=lambda r: (-len(r["models"]), r["gap"], -r["event"])):
            if hit["owner"] in seen:
                continue
            seen.add(hit["owner"])
            selected.append(hit)
            if len(selected) >= MAX_OTHERS:
                break
        links[eid] = selected
    return links


class ReleaseBody(HTMLParser):
    """Accept only visible text inside the release-note container, never sidebar, metadata or hrefs."""

    BLOCKS = {"li", "p", "div", "tr", "td", "th", "h1", "h2", "h3", "hr", "br", "pre"}
    IGNORE = {"style", "script", "noscript", "template", "svg", "button", "nav", "aside", "footer"}
    VOID = {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }

    def __init__(self):
        super().__init__()
        self.stack = []
        self.chunks = []
        self.done = False
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        data = dict(attrs)
        if not self.stack and not (
            tag == "div"
            and data.get("data-test-selector") == "body-content"
            and "markdown-body" in (data.get("class") or "").split()
        ):
            return
        if tag in self.BLOCKS:
            self.chunks.append("\n")
        if tag in self.VOID:
            return
        self.stack.append(tag)
        if (
            tag in self.IGNORE
            or "hidden" in data
            or data.get("aria-hidden") == "true"
            or "d-none" in (data.get("class") or "").split()
            or re.search(r"(?:display:\s*none|visibility:\s*hidden)", data.get("style") or "", re.I)
        ):
            self.ignored.append(len(self.stack))

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            return
        if self.ignored and self.ignored[-1] == len(self.stack):
            self.ignored.pop()
        self.stack.pop()
        if not self.stack:
            self.done = True
        elif tag in self.BLOCKS:
            self.chunks.append("\n")

    def handle_data(self, text):
        if self.stack and not self.ignored:
            self.chunks.append(text)

    def excerpt_text(self, body):
        self.feed(body.decode(errors="replace"))
        self.close()
        if not self.done:
            return ""
        return "\n".join(" ".join(row.split()) for row in "".join(self.chunks).splitlines() if row.strip())


def read_project(ref, read, check):
    """Use the original check and capture the text from that same bounded read, in memory only."""
    body = b""

    def capture(url, **kwargs):
        nonlocal body
        data = read(url, **kwargs)
        if url == ref["url"]:
            body = data
        return data

    status, valid = check(ref, capture)
    if not valid:
        return status, valid, ""
    if ref["kind"] == "bulletin":
        # editions.check verified that this exact excerpt was found on the pinned line.
        return status, valid, ref["excerpt"]
    try:
        text = ReleaseBody().excerpt_text(body)
    except (ValueError, AssertionError, IndexError):
        text = ""
    return status, valid, text


def snippet(ref, text, model):
    hit = mentions(text).get(model) if text else None
    begin = max(0, hit.start() - 48) if hit else 0
    end = hit.end() + 75 if hit else 0
    return dict(
        id=ref["id"],
        name=ref["name"],
        owner=ref["owner"],
        url=ref["url"],
        date=ref.get("published") or ref["time_hint"],
        label="发布时间" if ref.get("published") else ref.get("time_label"),
        term=hit[0] if hit else "",
        excerpt=(("…" if begin else "") + text[begin:end] + ("…" if end < len(text) else "")) if hit else "",
    )


def compare(lead, body, others, read, check, today):
    """Refresh at most two registered project documents, with no additional call to the main source."""
    result = []
    left = source_date(lead)
    if not left or left > today:
        return []
    stopped = False
    names = mentions(lead["excerpt"])
    visible = set(mentions(body))
    for target in others[:MAX_OTHERS]:
        right = source_date(target)
        if not right or right > today or abs((left - right).days) > DAYS or not separate(lead, target):
            continue
        shared = sorted(set(names) & set(mentions(target["excerpt"])))[:3]
        if not shared:
            continue
        other = ""
        reason = ""
        if not body:
            reason = "当前项目原文未核到，未发起额外请求"
        elif not visible.intersection(shared):
            reason = "当前原文缺少对应型号，未发起额外请求"
        elif stopped:
            reason = "上次请求受限，暂缓后续核对"
        else:
            try:
                status, valid, other = read_project(target, read, check)
                if not valid:
                    reason = status
                elif not other:
                    reason = "未定位另一项目的发布正文"
            except ReadError as exc:
                reason = "另一项目读取失败 · " + str(exc)
                stopped = exc.code in {"rate_limit", "proxy_denied", "blocked"}
            except (OSError, ValueError, KeyError, TypeError):
                reason = "另一项目格式或网络异常"
        for key in shared:
            first = snippet(lead, body, key)
            second = snippet(target, other, key)
            found = bool(first["term"] and second["term"])
            result.append(
                dict(
                    key=key,
                    label=names[key][0],
                    lead=first,
                    other=second,
                    matched=found,
                    reason=reason
                    or ("两份原文均提及该型号" if found else "原文没有同时匹配该型号，请人工复查"),
                )
            )
    return result


def summary(rows):
    matched = sum(row["matched"] for row in rows)
    return f"项目与型号组合 {len(rows)} 组，双方原文提及 {matched} 组。" + BOUNDARY
