"""Conservative event keys for Chinese and English. Never equate mere co-mentions."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from catalog import PRODUCT_NAMES

ALIASES = {
    "openai": r"open[ -]?ai|开放人工智能",
    "gpt": r"(?<![a-z])(?:chat[- ]?)?gpt(?![a-z])",
    "claude": r"(?<![a-z])claude|克劳德",
    "anthropic": r"anthropic",
    "google": r"google|谷歌",
    "deepmind": r"deep[ -]?mind|深度思维",
    "gemini": r"gemini|双子座模型",
    "microsoft": r"microsoft|微软",
    "copilot": r"copilot|副驾驶助手",
    "amazon": r"amazon|亚马逊|\baws\b",
    "nvidia": r"nvidia|英伟达|辉达|英偉達",
    "blackwell": r"blackwell|布莱克韦尔",
    "rubin": r"\brubin\b|鲁宾",
    "apple": r"apple|苹果公司|苹果",
    "meta": r"(?<![a-z])meta(?![a-z])|脸书",
    "llama": r"(?<![a-z])llama(?![a-z])",
    "alibaba": r"alibaba|阿里巴巴|阿里云|阿里",
    "qwen": r"qwen|通义千问|千问",
    "deepseek": r"deep[ -]?seek|深度求索",
    "bytedance": r"bytedance|字节跳动|字节",
    "doubao": r"doubao|豆包",
    "baidu": r"baidu|百度",
    "ernie": r"ernie|文心一言|文心大模型",
    "tencent": r"tencent|腾讯",
    "hunyuan": r"hunyuan|混元",
    "huawei": r"huawei|华为",
    "xiaomi": r"xiaomi|小米",
    "mistral": r"mistral|密斯特拉尔",
    "huggingface": r"hugging[ -]?face|抱抱脸",
    "xai": r"(?<![a-z])xai(?![a-z])",
    "grok": r"(?<![a-z])grok(?![a-z])",
    "github": r"github",
    "codex": r"codex",
    "sora": r"(?<![a-z])sora(?![a-z])",
    "zhipu": r"zhipu|智谱|z\.ai",
    "glm": r"(?<![a-z])glm",
    "moonshot": r"moonshot|月之暗面",
    "kimi": r"kimi",
    "chatgpt": r"chat[ -]?gpt",
    "midjourney": r"midjourney",
    "stability": r"stability ai|稳定性人工智能",
    "openclaw": r"openclaw|小龙虾智能体",
    "perplexity": r"perplexity",
    "minimax": r"minimax",
    "ollama": r"(?<![a-z])ollama",
    "vllm": r"(?<![a-z])vllm",
    "dify": r"(?<![a-z])dify",
    "cursor": r"(?<![a-z])cursor",
    "mcp": r"(?<![a-z])mcp(?![a-z])|模型上下文协议",
    "rag": r"(?<![a-z])rag(?![a-z])|检索增强生成",
    "tesla": r"tesla|特斯拉",
    "optimus": r"optimus|擎天柱机器人",
    "unitree": r"unitree|宇树",
    "paddleocr": r"paddleocr|飞桨ocr",
}
PRODUCTS = set(
    "gpt claude gemini copilot blackwell rubin llama qwen deepseek doubao ernie hunyuan grok codex sora glm kimi chatgpt midjourney openclaw minimax ollama vllm dify cursor optimus paddleocr".split()
)
ACTIONS = {
    "降价": r"降价|下调价格|降费|pric(?:e|ing) (?:cut|drop)|cuts? (?:[\w.-]+ ){0,4}prices?|cheaper",
    "涨价": r"提价|涨价|上调价格|price (?:rise|hike|increase)|raises? prices?",
    "融资": r"融资|募资|raises? (?:usd |us)?[\$\d]|funding round|secures? funding",
    "收购": r"收购|并购|acquir|acquisition|buys? |takeover",
    "合作": r"携手|达成合作|联手|结盟|partners? with|partnership|collaborat",
    "开源": r"开源|open[ -]sourc|open[ -]weight",
    "故障": r"宕机|中断|故障|崩溃|outage|goes down|disruption",
    "停售": r"暂停|下架|停用|停售|关停|shut(?:s|ting)? down|retir|deprecat|withdraw",
    "监管": r"禁令|监管|诉讼|起诉|起草|立法|regulat|lawsuit|\bsues?\b|\bbans?\b",
    "测评": r"测评|评测|实测|榜单|benchmark|review|evaluati|compares?",
    "发布": r"发布|上线|推出|亮相|开放使用|问世|更新|上新|官宣|首发|面世|launch|releas|introduc|announc|unveil|debuts?|rolls? out|now available",
}
CONTEXT = {
    "推理": r"推理|reasoning|inference",
    "编程": r"编程|代码|coding|\bcode\b",
    "图像": r"图像|绘图|图片|image|visual",
    "语音": r"语音|音频|audio|speech|voice",
    "视频": r"视频|video",
    "机器人": r"机器人|具身|robot|embodied",
    "芯片": r"显卡|算力|芯片|gpu|chip",
    "搜索": r"搜索|检索|search|retrieval",
    "智能体": r"智能体|\bagents?\b|agentic",
    "上下文": r"上下文|context",
    "安全": r"安全|隐私|privacy|security|safety",
    "训练": r"训练|training",
}
GROUPS = [{k: re.compile(r) for k, r in definition.items()} for definition in (ALIASES, ACTIONS, CONTEXT)]
STOP = set(
    "with from open free first get use ai new the and for model models this how why are its about using now supports that you through more use tool tools int api ai agent agents introduces release released update announces introduce launches releases new latest news project research language large llm version".split()
)
NUM = re.compile(r"(?<!\d)\d+(?:\.\d+)*(?:[a-z](?![a-z]))?")
NEGATIVE = re.compile(
    r"谣言|否认|并未|尚未|没有发布|将(?:于|在|推出|发布)|或将|据传|否决|假的|被曝|澄清|将要|可能|传闻|rumou?r|denies|did not|never |no plans|reportedly|unconfirmed|will (?:launch|release)|expected to|has not|not yet"
)
FLAVORS = re.compile(
    r"(?<![a-z])(ultra|pro|mini|flash|lite|nano|plus|max|preview|beta|alpha|sonnet|opus|haiku|turbo|coder|instruct)(?![a-z])"
)
GENERIC = re.compile(
    r"^(?:新版本发布|重大更新|产品更新|最新消息|更新日志|新模型发布|newrelease|productupdate|changelog|update|bugfixes|releasenotes)$"
)


def norm(value):
    return unicodedata.normalize("NFKC", value or "").casefold().replace("–", "-").replace("—", "-")


def text_key(text):
    return re.sub(r"[^\w.]+", "", norm(text)).replace("_", "")


def digest(text):
    return hashlib.sha256(text.casefold().encode()).hexdigest()


# Material amounts need the currency and magnitude. No FX conversions or guessed units.
UNITS = {
    "k": 1_000,
    "thousand": 1_000,
    "万": 10_000,
    "m": 10**6,
    "million": 10**6,
    "百万": 10**6,
    "亿": 10**8,
    "b": 10**9,
    "bn": 10**9,
    "billion": 10**9,
    "十亿": 10**9,
    "万亿": 10**12,
    "trillion": 10**12,
}
MONEY = re.compile(
    r"(?:\b(?:us)?[$]|[$]|usd\s*|人民币\s*|[¥￥€])\s*(\d+(?:\.\d+)?)\s*(billion|million|trillion|thousand|bn|[bmk]|十亿|百万|万亿|亿|万)?|(\d+(?:\.\d+)?)\s*(十亿|百万|万亿|亿|万)?\s*(美元|美金|人民币|欧元|元)"
)


def amounts(s):
    from decimal import Decimal

    money = []

    def parse(m):
        token = m[0]
        currency = (
            "USD"
            if "$" in token or "usd" in token or "美" in token
            else "EUR"
            if "欧" in token or "€" in token
            else "CNY"
        )
        qty = Decimal(m[1] or m[3]) * UNITS.get(m[2] or m[4], 1)
        money.append(currency + format(qty.normalize(), "f"))
        return " "

    rest = MONEY.sub(parse, s)
    return sorted(money), rest


def cues(title):
    s = norm(title)
    entities, actions, contexts = ([k for k, rx in group.items() if rx.search(s)] for group in GROUPS)
    if len(actions) > 1 and "发布" in actions:
        actions.remove("发布")
    # Numeric differences must not silently fuse versions, percentages or amounts.
    money, rest = amounts(s)
    nums = sorted(set(NUM.findall(rest)))
    tokens = sorted(set(re.findall(r"[a-z][a-z0-9]{2,}", s)) - STOP - set(entities))
    return dict(
        entities=entities,
        actions=actions,
        contexts=contexts,
        numbers=nums,
        tokens=tokens,
        money=money,
        flavors=sorted(set(FLAVORS.findall(s))),
        uncertain=bool(NEGATIVE.search(s)),
        percentages=sorted(re.findall(r"(\d+(?:\.\d+)?)\s*%", s)),
    )


def release_key(project, tag):
    tag = norm(str(tag)).strip()
    tag = re.sub(r"^v(?=\d)", "", tag)
    return f"release:{text_key(PRODUCT_NAMES.get(project, project))}:{tag}"


def identity(name, title, url, meta):
    if meta.get("doi"):
        return "doi:" + meta["doi"].casefold()
    if meta.get("series_id"):
        return meta["series_id"]
    if meta.get("version"):
        return release_key(name, meta["version"])
    if meta.get("paper_id"):
        return "paper:" + meta["paper_id"]
    u = urlsplit(url)
    if u.hostname in ("doi.org", "dx.doi.org"):
        return "doi:" + u.path.casefold().strip("/")
    if u.hostname in ("arxiv.org", "huggingface.co"):
        if match := re.match(r"/(?:abs|papers|pdf)/(\d{4}\.\d{4,5})", u.path):
            return "paper:" + match[1]
    return ""


def make_features(name, title, url, summary, meta):
    key = text_key(title)
    return dict(
        identity=identity(name, title, url, meta),
        text_key=key,
        body_key=digest(text_key(summary)) if len(text_key(summary)) >= 70 else "",
        cues=cues(title),
    )


def when(value):
    try:
        return datetime.fromisoformat(value).date().toordinal()
    except (ValueError, TypeError):
        return None


@dataclass(frozen=True)
class Match:
    event: int
    kind: str
    score: float
    reason: str


def compare(a, b):
    """Score a pair of temporally close stories, returning a reproducible explanation."""
    x, y = a["cues"], b["cues"]
    if x["uncertain"] != y["uncertain"] or x["numbers"] != y["numbers"] or x["flavors"] != y["flavors"]:
        return None
    if a["identity"] and b["identity"] and a["identity"] != b["identity"]:
        return None
    if x.get("money", []) != y.get("money", []) or x.get("percentages", []) != y.get("percentages", []):
        return None
    products = set(x["entities"]) & PRODUCTS
    other = set(y["entities"]) & PRODUCTS
    if products != other:
        return None
    entities = set(x["entities"]) & set(y["entities"])
    acts = set(x["actions"]) & set(y["actions"])
    if x["entities"] and y["entities"] and not entities:
        return None
    if x["actions"] and y["actions"] and (not acts or set(x["actions"]) != set(y["actions"])):
        return None
    contexts = set(x["contexts"]) & set(y["contexts"])
    if x["contexts"] and y["contexts"] and not contexts:
        return None
    terms = set(x["tokens"]) & set(y["tokens"])
    # Require a shared named subject and corroborating context rather than a broad tag.
    if (
        entities
        and acts
        and x.get("money")
        and acts.intersection({"融资", "收购"})
        and set(x["entities"]) == set(y["entities"])
    ):
        return (
            "anchor",
            0.95,
            "主体、动作和币种金额一致 · " + " / ".join(sorted(entities) + sorted(acts) + x["money"]),
        )
    if entities and acts and (products or len(entities) >= 2 or terms):
        specific = (
            bool(products and x["numbers"])
            or len(terms) >= 2
            or (len(entities) >= 2 and bool(contexts or terms))
        )
        if specific:
            dimensions = sorted(entities) + sorted(acts) + sorted(contexts) + x["numbers"] + sorted(terms)[:3]
            return "anchor", 0.92, "主体、动作和关键限定一致 · " + " / ".join(dimensions)
    s, t = a["text_key"], b["text_key"]
    if min(len(s), len(t)) >= 13 and abs(len(s) - len(t)) <= 0.2 * max(len(s), len(t)):
        ratio = SequenceMatcher(None, s, t, autojunk=False).ratio()
        if ratio >= 0.91 and (entities or len(terms) >= 3 or re.search(r"[\u4e00-\u9fff]", s)):
            return "similar", round(ratio, 3), f"相近标题 {ratio:.0%} · 数字及版本限定相同"
    return None


class Index:
    """All-history exact keys; bounded candidate sets for fuzzy matches."""

    def __init__(self):
        self.by_id = {}
        self.by_title = defaultdict(list)
        self.by_body = defaultdict(list)
        self.by_anchor = defaultdict(list)
        self.rows = []

    def add(self, event, features, timestamp):
        row = len(self.rows)
        self.rows.append((event, features, when(timestamp)))
        if key := features["identity"]:
            self.by_id[key] = event
        self.by_title[features["text_key"]].append(row)
        if key := features["body_key"]:
            self.by_body[key].append(row)
        for token in self.anchors(features):
            self.by_anchor[token].append(row)

    @staticmethod
    def anchors(features):
        cue = features["cues"]
        key = features["text_key"]
        return set(cue["entities"] + cue["tokens"][:5] + [key[:6], key[-6:]])

    def match(self, f, timestamp):
        key = f["identity"]
        if key and key in self.by_id:
            return Match(self.by_id[key], "identifier", 1, "相同版本、论文或专题标识 · " + key)
        day = when(timestamp)
        title = f["text_key"]
        for row in reversed(self.by_title.get(title, ())):
            eid, old, prev = self.rows[row]
            if key and old["identity"] and key != old["identity"]:
                continue
            if (
                GENERIC.match(title)
                or len(title) < 5
                or f["cues"].get("money") != old["cues"].get("money")
                or f["cues"].get("percentages") != old["cues"].get("percentages")
            ):
                continue
            if (not day or not prev or abs(day - prev) > 30) and len(title) < 20:
                continue
            return Match(eid, "title", 1, "规范化标题一致")
        if key.startswith("release:"):
            return None
        if f["body_key"]:
            for row in reversed(self.by_body.get(f["body_key"], ())):
                eid, old, prev = self.rows[row]
                if old["identity"] and (
                    old["identity"].startswith("release:") or (key and key != old["identity"])
                ):
                    continue
                if f["cues"]["numbers"] != old["cues"]["numbers"]:
                    continue
                if (set(f["cues"]["entities"]) & PRODUCTS) != (set(old["cues"]["entities"]) & PRODUCTS):
                    continue
                x, y = f["cues"], old["cues"]
                if any(x.get(k) != y.get(k) for k in ("uncertain", "flavors", "money", "percentages")):
                    continue
                if x["actions"] and y["actions"] and set(x["actions"]).isdisjoint(y["actions"]):
                    continue
                if x["entities"] and y["entities"] and set(x["entities"]).isdisjoint(y["entities"]):
                    continue
                return Match(eid, "syndication", 0.99, "公开摘要内容指纹一致")
        if not day:
            return None
        pool = set()
        for token in self.anchors(f):
            pool.update(self.by_anchor.get(token, [])[-120:])
        candidates = {}
        for row in sorted(pool, reverse=True):
            eid, old, prev = self.rows[row]
            if not prev or abs(day - prev) > 7 or old["identity"].startswith("release:"):
                continue
            if found := compare(f, old):
                kind, score, reason = found
                if eid not in candidates or score > candidates[eid].score:
                    candidates[eid] = Match(eid, kind, score, reason)
        best = sorted(candidates.values(), key=lambda m: -m.score)
        if best and (len(best) == 1 or best[0].score - best[1].score > 0.025):
            return best[0]
        return None


def release_info(ref):
    version = ref.get("version") or ""
    is_preview = bool(
        ref.get("prerelease")
        or re.search(
            r"(?:nightly|preview|canary|alpha|beta|pre-release|(?:^|[\d.-])(?:rc|a|b|dev)\d+|latest$)",
            version,
            re.I,
        )
    )
    return is_preview
