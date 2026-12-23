"""Chinese teaching materials, kept separate from evidence about any particular event."""

import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from string import Formatter

from .attribution import news, plain

FIELDS = {"news", "why", "example", "check", "flow", "risk", "concept", "ask", "hook", "label"}


@dataclass(frozen=True)
class Lesson:
    key: str
    concept: str
    flow: str
    why: str
    example: str
    risk: str
    check: str
    hook: str
    ask: str
    intro: str
    comment: str
    tags: str
    wx: list[str]
    xhs: list[str]
    essay: str
    note: str
    terms: dict[str, str]
    projects: tuple[str, ...] = ()
    manual: bool = False

    def __post_init__(self):
        if any(len(set(group)) != 5 or len(group) != 5 for group in (self.wx, self.xhs)):
            raise ValueError("标题需各有五个不同选项 · " + self.key)
        if any(len(t) > 20 for t in self.xhs) or self.flow.count("|") != 2:
            raise ValueError("笔记标题超长或步骤有误 · " + self.key)
        for body in (self.essay, self.note):
            refs = {field for _, field, _, _ in Formatter().parse(body) if field}
            if not refs <= FIELDS or "news" not in refs:
                raise ValueError("正文引用字段错误 · " + self.key)

    def materials(self):
        return self.wx[0], self.concept, self.flow, self.why, self.example, self.risk, self.check

    def write(self, ref, platform, signal):
        wx = platform == "微信"
        titles = self.wx if wx else self.xhs
        details = dict(
            why=self.why,
            example=self.example,
            risk=self.risk,
            check=self.check,
            ask=self.ask,
            hook=self.hook,
            concept=self.concept,
            flow=self.flow.replace("|", " → "),
            label=plain(ref.get("name", ""), 30),
            news=news(ref, signal, short=not wx),
        )
        body = (self.essay if wx else self.note).strip().format_map(details)
        if wx:
            body += "\n\n#AI知识"
        return dict(
            title=titles[0],
            titles=list(titles),
            intro=self.intro,
            body=body,
            tags="#AI知识 " + self.tags,
            comment=self.comment,
        )


@dataclass(frozen=True)
class Angle:
    lesson: Lesson
    anchor: str = ""
    phrase: str = ""
    field: str = ""

    def describe(self):
        if self.lesson.manual:
            return "材料有限，仅提供人工核对的写作角度"
        if not self.anchor:
            return "根据项目用途选择的背景知识，未确认本次变动涉及该技术"
        return f"{self.field}有「{self.anchor}」，用于选择科普角度"

    def data(self):
        return dict(
            key=self.lesson.key,
            concept=self.lesson.concept,
            title=self.lesson.wx[0],
            basis=self.describe(),
            anchor=self.anchor,
            manual=self.lesson.manual,
        )


@lru_cache
def library():
    found = {}
    for path in sorted((Path(__file__).parent / "lessons").glob("*.toml")):
        lesson = Lesson(key=path.stem, **tomllib.loads(path.read_text(encoding="utf8")))
        if lesson.concept in found:
            raise ValueError("重复的技术专题 " + lesson.concept)
        found[lesson.concept] = lesson
    return found


@lru_cache
def dictionary():
    # Fixed editorial vocabulary only. Never compile regular expressions from a feed.
    rules = []
    for lesson in library().values():
        for key, phrase in lesson.terms.items():
            token = re.escape(key)
            if key[0].isascii() and key[0].isalnum():
                token = r"(?<![a-z0-9])" + token
            if key[-1].isascii() and key[-1].isalnum():
                token += r"(?![a-z0-9])"
            rules.append((lesson, re.compile(token, re.I), phrase))
    return rules


def choices(ref):
    """Prefer a literal phrase in the title, then the abstract, then the project's domain."""
    name = ref.get("name", "")
    title = ref.get("title", "")
    abstract = ref.get("excerpt") or ""
    scored = []
    for lesson, rx, phrase in dictionary():
        for field, position, txt in [("题名", 0, title), ("摘要", 1, abstract)]:
            match = rx.search(txt)
            if not match:
                continue
            scored.append(((position, match.start(), -len(match[0])), Angle(lesson, match[0], phrase, field)))
            break
    candidates = {}
    for _, signal in sorted(scored, key=lambda x: x[0]):
        candidates.setdefault(signal.lesson.key, signal)
    for lesson in library().values():
        if name in lesson.projects:
            candidates.setdefault(lesson.key, Angle(lesson))
    if not candidates:
        category = ref.get("category")
        generic = "论文阅读" if category in ("研究", "论文") else "证据核对"
        fallback = library()[generic]
        candidates[fallback.key] = Angle(fallback)
    return list(candidates.values())


def select(ref, concept=None, *, used=()):
    angles = choices(ref)
    if concept:
        for a in angles:
            if a.lesson.concept == concept:
                return a
        if concept in library():
            # Historical articles keep their teaching topic. Do not fabricate a term match.
            return Angle(library()[concept])
    return recommend(angles, used)


def recommend(angles, used):
    # An article already written from this concept must not turn a later release
    # into a copy. Consider other literal terms; do not invent a new one.
    return next((a for a in angles if a.anchor and a.lesson.concept not in used), angles[0])


def compose(event, card, note, platform):
    ref = note["evidence"][0]
    full = {
        "title": event["title"],
        "name": event["analysis"]["source"],
        "category": event["analysis"].get("category"),
        **ref,
    }
    signal = select(full, card["concept"])
    return signal.lesson.write(full, platform, signal)
