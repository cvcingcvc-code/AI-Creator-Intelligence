"""Small, literal release-note translations for a teaching angle.

A term in an index cannot establish a feature. Match a complete scoped clause
in a canonical release body and locate the same words in the already saved
abstract. Persist offsets only. Neither the source text nor a model supplies
the Chinese prose. Unsupported constructions deliberately have no translation.
"""

import hashlib
import json
import re
from dataclasses import dataclass

from model_mentions import source_date


@dataclass(frozen=True)
class Pattern:
    project: str
    lesson: str
    phrase: str
    long: str
    short: str
    end: str = r"(?=$|\.?(?: |$)(?:\(#\d+\)|by @|$)|\.(?: |$))"
    start: str = r"(?:^|(?<=\. ))"

    def match(self, body):
        return re.search(self.start + "(?P<clause>" + self.phrase + ")" + self.end, body, re.M)


# Named substitutions accept only fixed families and bounded version numbers.
# No benchmark, price, unqualified performance claim or arbitrary source strings.
RULES = {
    "context_default": Pattern(
        "Claude Code",
        "context",
        r"Added Claude (?P<family>Opus|Sonnet|Haiku) (?P<ver>\d{1,2}\.\d{1,2}) \(claude-(?:opus|sonnet|haiku)-\d{1,2}-\d{1,2}\), now the default (?P=family) model on most plans and providers — (?P<size>\d{1,3}[MK]) context",
        "新加入的 Claude {family} {ver} 旁边写着「{size} context」。按更新说明，多数套餐和服务商会把它当作 {family} 系列的默认型号。",
        "更新说明里，新加入的 Claude {family} {ver} 的上下文容量标成了「{size}」。",
        end=r"(?=, \$|\.$|$)",
    ),
    "parameter_scope": Pattern(
        "Claude Code",
        "mcp",
        r"Added support in settings files for deny and ask rules on one parameter of an MCP tool",
        "这次的更新把权限控制细化到了参数。按项目说明，在设置文件里，可以针对 MCP 工具的某一个参数，要求先询问或直接拒绝。",
        "按这次的说明，MCP 工具的某个参数也能单独设成先询问或直接拒绝。",
        end=r"(?=, such as |\.$|$)",
    ),
    "cli_effort": Pattern(
        "OpenAI Codex",
        "reasoning",
        r"Set reasoning effort with --effort in codex exec and codex review",
        "这次的说明明确列出两个用法。执行任务和审查代码时，都能通过 --effort 调整推理投入。对应的命令是 codex exec 和 codex review。",
        "按更新说明，执行任务和审查代码时都能用 --effort 调整推理投入。",
    ),
    "project_limits": Pattern(
        "OpenAI Python",
        "limits",
        r"api: show which project rate limits inherit organization defaults",
        "更新清单给了一个排查线索。项目的请求频率上限有些沿用组织的默认值，接口可以显示哪些限制来自这一层。",
        "按更新清单，接口能显示项目的哪些请求限额沿用了组织默认值。",
    ),
    "audio_turns": Pattern(
        "OpenAI Python",
        "turns",
        r"api: add Live speech eagerness, audio delegation and WebRTC video",
        "更新清单把 speech eagerness 列为实时语音接口的新增选项。这个词和对话里什么时候该接话有关。",
        "这次的实时语音接口更新列出一个和接话时机有关的选项，叫 speech eagerness。",
    ),
    "transcript": Pattern(
        "OpenAI Python",
        "speech",
        r"api: clarify when a transcription update disables turn detection",
        "更新里有一条专门讲转写设置。修改这些设置时，什么情况下会关闭对话轮次检测？项目在这一版里补充了说明。",
        "更新说明专门澄清了哪些转写更新会关闭对话轮次检测。",
    ),
    "quantized_import": Pattern(
        "Ollama",
        "quantization",
        r"mlxrunner: add (?P<name>NemoChonk) \(Mistral (?P<ver>\d{1,2}(?:\.\d{1,2})?)\) with quantized trunk import",
        "在这份更新清单里，{name}（Mistral {ver}）有个容易略过的细节。加载模型时，MLX 运行组件能导入量化后的主干部分。",
        "这次的改动里，{name}（Mistral {ver}）的模型主干可以用量化后的形式导入。",
    ),
    "local_model": Pattern(
        "Ollama",
        "local",
        r"NVIDIA's (?P<model>nemotron-\d{1,2}(?:\.\d{1,2})?-decision) is now supported locally in Ollama",
        "项目说，NVIDIA 的 {model} 现在能在本机运行。",
        "按说明，NVIDIA 的 {model} 现在支持本地运行。",
    ),
    "hnsw_build": Pattern(
        "Qdrant",
        "index",
        r"Enable PiPNN by default, build HNSW indices",
        "按项目的更新说明，构建 HNSW 这种图索引时，用来建图的 PiPNN 选项已经默认开启了。",
        "更新里写到，构建 HNSW 图索引时的 PiPNN 选项默认开启了。",
        start=r"^(?:#\d+ - )?",
        end=r"(?= several times faster \[docs\]$|\.$|$)",
    ),
    "artifact_tools": Pattern(
        "Open WebUI",
        "permissions",
        r"An artifact can use tools with your permission",
        "项目用 artifact 指代聊天里做出来的作品。更新说明写到，这些作品也可以调用工具，前提是先得到你的许可。",
        "更新说明里有个前提。聊天里做出的作品要调用工具，得先经过你的许可。",
    ),
    "team_knowledge": Pattern(
        "Open WebUI",
        "retrieval",
        r"Share a project folder, model or knowledge base with a team, then pin it on the team’s overview so members can find it",
        "更新说明把知识库和项目文件夹、模型一起列为可以与团队共享的内容。共享之后，还能把它们固定在团队概览页，方便成员找到入口。",
        "按这次的说明，可以把共享的知识库固定在团队概览页，方便同事找到入口。",
    ),
    "separate_serving": Pattern(
        "vLLM",
        "serving",
        r"New models: (?P<model>Kimi K\d{1,2}\.\d{1,2} Pro) is now fully servable across NVIDIA Blackwell and AMD MI355X with specialized decode, DCP, P/D disaggregation, and GQA DSpark drafts",
        "项目在介绍 {model} 的部署时，列出了 NVIDIA Blackwell 和 AMD MI355X 两种硬件。一起出现的 P/D disaggregation，说的是把处理输入和生成输出分开部署。",
        "项目在介绍 {model} 的部署时，提到了把处理输入和生成输出分开部署。",
        end=r"(?= \(#\d+)",
    ),
    "embedded_desktop": Pattern(
        "Open WebUI",
        "workflow",
        r"If you used the standalone Open WebUI Computer \(cptr\) app, that workflow is now built into Open WebUI",
        "给用过独立版 Open WebUI Computer 的人，更新里有一句专门的说明。原来在那个应用里跑的工作流，现在内置到了 Open WebUI。",
        "项目说，原来在独立版 Open WebUI Computer 里用的工作流，现在内置到了主应用。",
    ),
    "last_block": Pattern(
        "LangChain",
        "structure",
        r"fix\(anthropic,langchain\): parse structured output from the last text block",
        "项目在 Anthropic 相关的修复里写到，解析结构化输出时，要从最后一段文本里取结果。",
        "这次与 Anthropic 有关的修复，改成从最后一段文本解析结构化输出。",
    ),
    "ocr_pipeline": Pattern(
        "PaddleOCR",
        "ocr",
        r"(?P<model>PaddleOCR-VL-\d{1,2}\.\d{1,2}) is the default document parsing pipeline in PaddleOCR (?P<version>\d{1,2}\.\d{1,2}\.\d{1,2})",
        "项目把 {model} 列为这个版本解析文档时默认使用的方案。",
        "项目写明，默认用 {model} 解析文档。",
    ),
    "control_tokens": Pattern(
        "Transformers",
        "tokens",
        r"Honor tokenizer-configured control-token sanitization in chat templates",
        "清单里有一项关于聊天模板的改动。处理控制词元时，模板要遵循分词器里配置的清理规则。",
        "更新要求聊天模板按分词器的配置清理控制词元。",
    ),
}


def identity(ref):
    fields = [
        ref.get(k)
        for k in ("id", "name", "owner", "url", "version", "title", "excerpt", "published", "time_hint")
    ]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def consistent(name, ref, text):
    if name == "context_default":
        alias = f"claude-{text['family'].lower()}-{text['ver'].replace('.', '-')}"
        return f"({alias})" in text[0] and not text["size"].startswith("0")
    if name == "ocr_pipeline":
        return (ref.get("version") or "").removeprefix("v") == text["version"]
    return True


def supports(ref):
    return ref.get("kind") in {"github", "atom"} and any(
        rule.project == ref["name"] for rule in RULES.values()
    )


QUALIFIER = re.compile(
    r"\b(?:not|never|without|false|planned|proposed|future|pending|revert(?:ed)?|rollback|preview|experimental|deprecated|disabled|removed|except|unless)\b"
    r"|\bdraft(?=$|[:\-]| (?:changes|features|notes|release|version)\b)|仍未|暂未|取消|计划|假设",
    re.I,
)
CORRECTION = re.compile(
    r"^(?:correction\b|erratum\b|revert(?:ed)?\b|this (?:was|has been) (?:reverted|withdrawn)|更正|以上改动已撤回)",
    re.I,
)


def passages(ref, body, checked):
    if not body or not supports(ref):
        return []
    stamp = source_date(ref)
    if not stamp or stamp.isoformat() > checked[:10]:
        return []
    out = []
    abstract = ref["excerpt"]
    for key, rule in RULES.items():
        if rule.project != ref["name"]:
            continue
        m = rule.match(body)
        if not m or not consistent(key, ref, m):
            continue
        quote = m["clause"]
        at = abstract.find(quote)
        if at < 0 or abstract.count(quote) != 1:
            continue
        # Decline ambiguous or contradicted contexts even when one line matches.
        before = abstract[:at].rsplit(". ", 1)[-1].rsplit(" - ", 1)[-1][-88:]
        prior = body[: m.start()].rstrip().splitlines()
        after = body[m.end() : m.end() + 300].lstrip(" .\n\t")
        following = body[m.end() : m.end() + 500].partition("\n")[2].lstrip()
        if (
            QUALIFIER.search(before)
            or (prior and QUALIFIER.search(prior[-1][:95]))
            or CORRECTION.search(after)
            or CORRECTION.search(following)
        ):
            continue
        out.append(dict(rule=key, begin=at, end=at + len(quote), checked=checked, source=identity(ref)))
    return out


def detail(ref, signal):
    """Resolve only an approved clause for the selected lesson, using the saved excerpt."""
    if (
        not ref.get("verified")
        or ref.get("channel") != "项目发布"
        or not signal.anchor
        or signal.field != "摘要"
    ):
        return None
    for item in ref.get("passages") or []:
        rule = RULES.get(item["rule"])
        if (
            not rule
            or rule.project != ref.get("name")
            or signal.lesson.key != rule.lesson
            or item["source"] != identity(ref)
        ):
            continue
        quote = ref["excerpt"][item["begin"] : item["end"]]
        m = re.fullmatch(rule.phrase, quote)
        if not m or not consistent(item["rule"], ref, m) or signal.anchor not in quote:
            continue
        return dict(
            key=item["rule"],
            quote=quote,
            checked=item["checked"],
            long=rule.long.format(**m.groupdict()),
            short=rule.short.format(**m.groupdict()),
        )
    return None
