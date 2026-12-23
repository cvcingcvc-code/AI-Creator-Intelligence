"""Source ownership and routing. A mirror never grants a second independent vote."""

from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    kind: str
    owner: str
    category: str
    attribution: str
    trust: int
    region: str = "海外"
    project: str = ""
    alternatives: tuple[str, ...] = ()
    ai_only: bool = False
    enabled: bool = True
    sample_bytes: int = 0


# Preserve v0.1 endpoint identities and switches. Multiple projects may share a publisher.
PROJECTS = {
    "Ollama": "ollama/ollama",
    "Claude Code": "anthropics/claude-code",
    "OpenAI Codex": "openai/codex",
    "vLLM": "vllm-project/vllm",
    "Transformers": "huggingface/transformers",
    "Gemini CLI": "google-gemini/gemini-cli",
    "OpenAI Python": "openai/openai-python",
    "LangChain": "langchain-ai/langchain",
    "AutoGen": "microsoft/autogen",
    "Dify": "langgenius/dify",
}
PROJECT_OWNERS = {
    "Ollama": "Ollama",
    "Claude Code": "Anthropic",
    "OpenAI Codex": "OpenAI",
    "vLLM": "vLLM Project",
    "Transformers": "Hugging Face",
    "Gemini CLI": "Google",
    "OpenAI Python": "OpenAI",
    "LangChain": "LangChain",
    "AutoGen": "Microsoft",
    "Dify": "LangGenius",
}

RELEASES = [
    ("ComfyUI", "Comfy-Org/ComfyUI", "Comfy Org", "产品"),
    ("llama.cpp", "ggml-org/llama.cpp", "Hugging Face", "开源"),
    ("PaddleOCR", "PaddlePaddle/PaddleOCR", "百度", "产业"),
    ("SGLang", "sgl-project/sglang", "SGLang", "开源"),
    ("TensorRT-LLM", "NVIDIA/TensorRT-LLM", "NVIDIA", "产业"),
    ("LlamaIndex", "run-llama/llama_index", "LlamaIndex", "开源"),
    ("MLflow", "mlflow/mlflow", "MLflow / Databricks", "产业"),
    ("ONNX Runtime", "microsoft/onnxruntime", "Microsoft", "产业"),
    ("Milvus", "milvus-io/milvus", "Milvus / Zilliz", "产业"),
    ("Qdrant", "qdrant/qdrant", "Qdrant", "产业"),
    ("Weaviate", "weaviate/weaviate", "Weaviate", "产业"),
    ("MLX", "ml-explore/mlx", "Apple", "开源"),
    ("Open WebUI", "open-webui/open-webui", "Open WebUI", "产品"),
    ("Browser Use", "browser-use/browser-use", "Browser Use", "产品"),
    ("AgentScope", "agentscope-ai/agentscope", "阿里巴巴", "开源"),
    ("LM Evaluation Harness", "EleutherAI/lm-evaluation-harness", "EleutherAI", "研究"),
]
# Project owners, not mirrors. Prefer JSON only when this source publishes usable dates
# and item counters. Atom supplies an explicit update time or no time at all.
INDUSTRY_RELEASES = {
    # name: (repository, publisher, category, region, get publication and reactions)
    "MinerU": ("opendatalab/MinerU", "OpenDataLab", "产品", "国内", True),
    "FunASR": ("modelscope/FunASR", "阿里巴巴", "开源", "国内", True),
    "WeKnora": ("Tencent/WeKnora", "腾讯", "产品", "国内", True),
    "RAGFlow": ("infiniflow/ragflow", "InfiniFlow", "产业", "国内", True),
    "LightRAG": ("HKUDS/LightRAG", "HKUDS", "研究", "国内", False),
    "DeerFlow": ("bytedance/deer-flow", "字节跳动", "开源", "国内", False),
    "Spring AI Alibaba": ("alibaba/spring-ai-alibaba", "阿里巴巴", "产业", "国内", False),
    "MaxKB": ("1Panel-dev/MaxKB", "FIT2CLOUD", "产品", "国内", False),
    "LeRobot": ("huggingface/lerobot", "Hugging Face", "开源", "海外", True),
    "Isaac Lab": ("isaac-sim/IsaacLab", "NVIDIA", "产业", "海外", True),
    "MuJoCo": ("google-deepmind/mujoco", "Google", "研究", "海外", False),
    "Supervision": ("roboflow/supervision", "Roboflow", "开源", "海外", True),
    "Ultralytics": ("ultralytics/ultralytics", "Ultralytics", "产业", "海外", True),
    "Transformers.js": ("huggingface/transformers.js", "Hugging Face", "开源", "海外", False),
    "OpenHands": ("OpenHands/OpenHands", "OpenHands", "产品", "海外", False),
}

# Editorial scope of registered projects. Separate from technical terms extracted
# from an item. Nothing here grants a match to a writing lesson or a public signal.
PROJECT_FIELDS = {
    **dict.fromkeys(("LeRobot", "Isaac Lab", "MuJoCo"), "机器人与具身智能"),
    **dict.fromkeys(("MinerU", "GLM-OCR · 项目动态"), "AI 办公"),
    **dict.fromkeys(
        ("RAGFlow", "WeKnora", "LightRAG", "UltraRAG · 项目动态", "RAGFlow · 项目动态", "MaxKB"),
        "AI 搜索与 GEO",
    ),
    **dict.fromkeys(("Qwen-Agent · 项目动态", "DeerFlow", "Spring AI Alibaba"), "AI Agent"),
    "OpenHands": "AI 编程",
    "AI-Trader · 项目动态": "AI 金融",
}

PACKAGES = [
    ("Mistral AI SDK", "mistralai", "Mistral AI"),
    ("Cohere SDK", "cohere", "Cohere"),
    ("Groq SDK", "groq", "Groq"),
    ("Cerebras SDK", "cerebras-cloud-sdk", "Cerebras"),
    ("Together SDK", "together", "Together AI"),
    ("Replicate SDK", "replicate", "Replicate"),
    ("ElevenLabs SDK", "elevenlabs", "ElevenLabs"),
    ("Pydantic AI", "pydantic-ai", "Pydantic"),
    ("BentoML", "bentoml", "BentoML"),
    ("LlamaIndex · PyPI", "llama-index", "LlamaIndex"),
    ("OpenAI Python · PyPI", "openai", "OpenAI"),
    ("Transformers · PyPI", "transformers", "Hugging Face"),
    ("vLLM · PyPI", "vllm", "vLLM Project"),
]
# For clustering project/package reports. Never infer that two different libraries
# owned by one company have the same release.
PRODUCT_NAMES = {
    "LlamaIndex · PyPI": "LlamaIndex",
    "OpenAI Python · PyPI": "OpenAI Python",
    "Transformers · PyPI": "Transformers",
    "vLLM · PyPI": "vLLM",
    "Claude Code · npm": "Claude Code",
}

RAW = "https://raw.githubusercontent.com/"
PROVIDER_FEEDS = [
    Source("OpenAI", "https://openai.com/news/rss.xml", "rss", "OpenAI", "新闻", "机构声明", 13),
    Source(
        "DeepMind",
        "https://deepmind.google/blog/rss.xml",
        "rss",
        "Google",
        "研究",
        "机构声明",
        13,
        alternatives=("https://deepmind.google/discover/blog/rss.xml",),
    ),
    Source(
        "Google AI",
        "https://blog.google/technology/ai/rss/",
        "rss",
        "Google",
        "新闻",
        "机构声明",
        13,
        alternatives=("https://blog.google/innovation-and-ai/technology/ai/rss/",),
    ),
    Source(
        "Microsoft AI",
        "https://blogs.microsoft.com/ai/feed/",
        "rss",
        "Microsoft",
        "新闻",
        "机构声明",
        13,
        alternatives=("https://blogs.microsoft.com/blog/tag/ai/feed/",),
    ),
    Source("NVIDIA", "https://blogs.nvidia.com/feed/", "rss", "NVIDIA", "产业", "机构声明", 13, ai_only=True),
    Source(
        "Hugging Face",
        "https://huggingface.co/blog/feed.xml",
        "rss",
        "Hugging Face",
        "研究",
        "机构声明",
        13,
        alternatives=(RAW + "huggingface/blog/main/_blog.yml",),
    ),
    Source(
        "arXiv · AI",
        "https://rss.arxiv.org/rss/cs.AI",
        "rss",
        "arXiv",
        "论文",
        "预印本",
        12,
        alternatives=(
            "https://export.arxiv.org/api/query?search_query=cat:cs.AI&max_results=30&sortBy=submittedDate&sortOrder=descending",
        ),
    ),
    Source(
        "Product Hunt",
        "https://www.producthunt.com/feed",
        "rss",
        "Product Hunt",
        "产品",
        "产品目录",
        8,
        ai_only=True,
    ),
    Source(
        "IT之家",
        "https://www.ithome.com/rss/",
        "rss",
        "IT之家",
        "新闻",
        "媒体报道",
        10,
        region="国内",
        ai_only=True,
    ),
    Source(
        "机器之心",
        "https://www.jiqizhixin.com/rss",
        "rss",
        "机器之心",
        "新闻",
        "媒体报道",
        10,
        region="国内",
        alternatives=("https://www.jiqizhixin.com/",),
    ),
    Source(
        "量子位",
        "https://www.qbitai.com/feed",
        "rss",
        "量子位",
        "新闻",
        "媒体报道",
        10,
        region="国内",
        alternatives=("https://www.qbitai.com/feed/",),
    ),
    Source(
        "Hacker News",
        "https://hn.algolia.com/api/v1/search?query=LLM&tags=story",
        "hn",
        "Hacker News",
        "社区",
        "社区线索",
        8,
    ),
    Source("Anthropic News", "https://www.anthropic.com/news", "news", "Anthropic", "新闻", "机构声明", 14),
]

NEWS = [
    ("MIT News · AI", "news.mit.edu/rss/topic/artificial-intelligence2", "MIT", "研究"),
    ("TechCrunch AI", "techcrunch.com/category/artificial-intelligence/feed/", "TechCrunch", "新闻"),
    ("IEEE Spectrum AI", "spectrum.ieee.org/feeds/topic/artificial-intelligence.rss", "IEEE", "产业"),
    ("VentureBeat AI", "venturebeat.com/category/ai/feed/", "VentureBeat", "产业"),
    ("The Verge AI", "www.theverge.com/rss/ai-artificial-intelligence/index.xml", "Vox Media", "新闻"),
    ("Google Research", "research.google/blog/rss/", "Google", "研究"),
    ("GitHub AI & ML", "github.blog/ai-and-ml/feed/", "Microsoft", "开源"),
    ("Simon Willison", "simonwillison.net/tags/ai/atom/everything/", "Simon Willison", "社区"),
    ("MIT Technology Review", "www.technologyreview.com/topic/artificial-intelligence/feed/", "MIT", "产业"),
    ("Microsoft Research", "www.microsoft.com/en-us/research/feed/", "Microsoft", "研究"),
    ("36氪", "36kr.com/feed", "36氪", "产业"),
    ("雷峰网", "www.leiphone.com/feed", "雷峰网", "产业"),
    ("Apple ML Research", "machinelearning.apple.com/rss.xml", "Apple", "研究"),
    ("MarkTechPost", "www.marktechpost.com/feed/", "MarkTechPost", "新闻"),
]
RESEARCH_ORGS = [
    ("DeepMind · 研究项目", "google-deepmind", "Google", "研究"),
    ("Google Research · 项目", "google-research", "Google", "研究"),
    ("微软 · AI 工程", "microsoft", "Microsoft", "产业"),
    ("NVIDIA · AI 工程", "NVIDIA", "NVIDIA", "产业"),
    ("OpenAI · 公开项目", "openai", "OpenAI", "研究"),
    ("Anthropic · 公开项目", "anthropics", "Anthropic", "研究"),
]

CHANNELS = [
    Source(
        "Agents Radar · 产品与机构",
        RAW + "duanyytop/agents-radar/master/manifest.json",
        "radar_links",
        "Agents Radar",
        "产品",
        "聚合线索",
        6,
    ),
    Source(
        "AI Search · 新闻索引",
        RAW + "Jackychen-12/AI-Search/main/data/items.json",
        "news_index",
        "AI Search",
        "新闻",
        "聚合线索",
        6,
    ),
    Source(
        "Anthropic Cookbook",
        RAW + "anthropics/anthropic-cookbook/main/registry.yaml",
        "cookbook",
        "Anthropic",
        "产品",
        "官方教程",
        13,
    ),
    Source(
        "ACL Anthology · AACL 2026",
        RAW + "acl-org/acl-anthology/master/data/xml/2026.aacl.xml",
        "acl",
        "ACL",
        "论文",
        "会议论文",
        14,
    ),
    Source(
        "AI Safety HOT",
        RAW + "wuyoscar/AISafetyHot/main/status.json",
        "daily_index",
        "AI Safety HOT",
        "论文",
        "论文索引",
        8,
        project="wuyoscar/AISafetyHot",
    ),
    Source(
        "多模态研究索引",
        RAW + "RowanSu/MultimodalAIHot-Hub/main/status.json",
        "daily_index",
        "MultimodalAIHot",
        "论文",
        "论文索引",
        8,
        project="RowanSu/MultimodalAIHot-Hub",
    ),
    Source(
        "OpenAI Cookbook",
        RAW + "openai/openai-cookbook/main/registry.yaml",
        "cookbook",
        "OpenAI",
        "产品",
        "官方教程",
        13,
    ),
    Source(
        "DAIR.AI 论文周报",
        RAW + "dair-ai/ML-Papers-of-the-Week/main/README.md",
        "dair",
        "DAIR.AI",
        "论文",
        "论文导读",
        9,
    ),
    Source(
        "CV 论文索引",
        RAW + "Vincentqyw/cv-arxiv-daily/main/README.md",
        "cv_papers",
        "CV arXiv Daily",
        "论文",
        "论文索引",
        9,
    ),
    Source(
        "每日论文索引",
        RAW + "AtharvaDomale/Daily-HuggingFace-AI-Papers/main/data/latest.json",
        "hf_papers",
        "Daily HF AI Papers",
        "论文",
        "论文索引",
        9,
    ),
    Source(
        "具身智能周刊",
        RAW + "kingdream-cn/embodied-ai-weekly/main/README.md",
        "robotics",
        "具身智能周刊",
        "产业",
        "行业周刊",
        10,
        region="国内",
    ),
    Source(
        "科技爱好者周刊",
        RAW + "ruanyf/weekly/master/README.md",
        "weekly",
        "阮一峰",
        "新闻",
        "作者评论",
        9,
        region="国内",
    ),
    Source(
        "Agents Radar",
        RAW + "duanyytop/agents-radar/master/feed.xml",
        "digest",
        "Agents Radar",
        "新闻",
        "聚合线索",
        6,
    ),
    Source(
        "Claude Code · npm",
        "https://registry.npmjs.org/@anthropic-ai%2Fclaude-code",
        "npm",
        "Anthropic",
        "产品",
        "发行登记",
        13,
        project="@anthropic-ai/claude-code",
    ),
    Source(
        "Candle · Rust",
        "https://crates.io/api/v1/crates/candle-core",
        "crates",
        "Hugging Face",
        "开源",
        "发行登记",
        12,
        project="candle-core",
    ),
]


@dataclass(frozen=True)
class Journal:
    repo: str
    branch: str
    directory: str
    owner: str
    category: str
    attribution: str = "机构声明"

    @property
    def index(self):
        return f"https://api.github.com/repos/{self.repo}/contents/{self.directory}"

    @property
    def browse(self):
        return f"https://github.com/{self.repo}/blob/{self.branch}/{self.directory}/"

    @property
    def raw(self):
        return f"{RAW}{self.repo}/{self.branch}/{self.directory}/"


JOURNALS = {
    "vLLM 技术博客": Journal("vllm-project/vllm-project.github.io", "main", "_posts", "vLLM Project", "研究"),
    "Smol.AI 日报": Journal(
        "smol-ai/ainews-web-2025", "main", "src/content/issues", "Smol.AI", "新闻", "聚合线索"
    ),
    **{
        "Cloudflare · " + name: Journal(
            "cloudflare/cloudflare-docs",
            "production",
            "src/content/changelog/" + folder,
            "Cloudflare",
            category,
        )
        for name, folder, category in [
            ("AI Gateway", "ai-gateway", "产业"),
            ("AI Search", "ai-search", "产品"),
            ("Agents SDK", "agents", "开源"),
            ("Workers AI", "workers-ai", "产业"),
            ("Vectorize", "vectorize", "产品"),
        ]
    },
}

PAPER_WINDOWS = {"2026.emnlp", "2026.findings", "2026.acl"}
RESEARCH_VOLUMES = [
    ("EMNLP · 2026 论文选读", "2026.emnlp", "会议论文"),
    ("Findings · 2026 论文选读", "2026.findings", "会议论文"),
    ("ACL · 2026 论文选读", "2026.acl", "会议论文"),
    ("TACL · 2026", "2026.tacl", "期刊论文"),
    ("Computational Linguistics · 2026", "2026.cl", "期刊论文"),
    ("WMT · 2026", "2026.wmt", "会议论文"),
]


@dataclass(frozen=True)
class Bulletin:
    repository: str
    chinese: str
    owner: str
    category: str

    @property
    def index(self):
        return f"https://github.com/{self.repository}/commits/main/{self.chinese}.atom"


BULLETINS = {
    "MiniCPM · 项目动态": Bulletin("OpenBMB/MiniCPM-o", "README_zh.md", "OpenBMB", "产品"),
    "DiffSynth · 项目动态": Bulletin("modelscope/DiffSynth-Studio", "README_zh.md", "阿里巴巴", "开源"),
    "ms-swift · 项目动态": Bulletin("modelscope/ms-swift", "README_CN.md", "阿里巴巴", "开源"),
    "PaddleOCR · 项目动态": Bulletin("PaddlePaddle/PaddleOCR", "readme/README_cn.md", "百度", "产业"),
    "LightX2V · 项目动态": Bulletin("ModelTC/LightX2V", "README_zh.md", "ModelTC", "产业"),
    "Qwen-Agent · 项目动态": Bulletin("QwenLM/Qwen-Agent", "README_CN.md", "阿里巴巴", "产品"),
    "GLM-OCR · 项目动态": Bulletin("zai-org/GLM-OCR", "README_zh.md", "智谱", "产品"),
    "UltraRAG · 项目动态": Bulletin("OpenBMB/UltraRAG", "docs/README_zh.md", "OpenBMB", "研究"),
    "AI-Trader · 项目动态": Bulletin("HKUDS/AI-Trader", "README_ZH.md", "HKUDS", "研究"),
    "RAGFlow · 项目动态": Bulletin("infiniflow/ragflow", "README_zh.md", "InfiniFlow", "产业"),
}


def build():
    catalog = []
    for name, repo in PROJECTS.items():
        catalog.append(
            Source(
                name,
                f"https://api.github.com/repos/{repo}/releases?per_page=10",
                "github",
                PROJECT_OWNERS[name],
                "产品" if name in ("Claude Code", "Dify", "Gemini CLI", "OpenAI Codex", "Ollama") else "开源",
                "项目发布",
                14,
                project=repo,
                alternatives=(
                    (RAW + "anthropics/claude-code/main/feed.xml", f"https://github.com/{repo}/releases.atom")
                    if name == "Claude Code"
                    else (f"https://github.com/{repo}/releases.atom",)
                ),
            )
        )
    catalog.extend(PROVIDER_FEEDS)
    entries = {
        name: (
            repo,
            owner,
            category,
            "国内" if owner in ("百度", "阿里巴巴") else "海外",
            name in {"MLX", "Qdrant", "Milvus", "ComfyUI", "SGLang", "Open WebUI"},
        )
        for name, repo, owner, category in RELEASES
    }
    for name, (repo, owner, category, region, enriched) in (entries | INDUSTRY_RELEASES).items():
        atom = f"https://github.com/{repo}/releases.atom"
        catalog.append(
            Source(
                name,
                f"https://api.github.com/repos/{repo}/releases?per_page=6" if enriched else atom,
                "github" if enriched else "atom",
                owner,
                category,
                "项目发布",
                14,
                project=repo,
                alternatives=(atom,) if enriched else (),
                region=region,
            )
        )
    for name, pkg, owner in PACKAGES:
        catalog.append(
            Source(
                name,
                f"https://pypi.org/rss/project/{pkg}/releases.xml",
                "pypi",
                owner,
                "产品",
                "发行登记",
                13,
                project=pkg,
            )
        )
    for name, org, owner, category in RESEARCH_ORGS:
        order = "pushed" if org == "google-deepmind" else "created"
        catalog.append(
            Source(
                name,
                f"https://api.github.com/orgs/{org}/repos?type=public&sort={order}&direction=desc&per_page=30",
                "org",
                owner,
                category,
                "机构项目",
                12,
                project=org,
                ai_only=True,
            )
        )
    catalog.extend(CHANNELS)
    for name, spec in BULLETINS.items():
        catalog.append(
            Source(
                name,
                spec.index,
                "bulletin",
                spec.owner,
                spec.category,
                "机构声明",
                12,
                region="国内",
                project=spec.repository,
            )
        )
    for name, path, owner, category in NEWS:
        publisher = (
            "机构声明"
            if owner in {"Microsoft", "Google", "Apple"} or name == "MIT News · AI"
            else "作者评论"
            if category == "社区"
            else "媒体报道"
        )
        catalog.append(
            Source(
                name,
                "https://" + path,
                "rss",
                owner,
                category,
                publisher,
                11,
                region="国内" if name in ("36氪", "雷峰网") else "海外",
                ai_only=name in ("36氪", "雷峰网", "Microsoft Research"),
            )
        )
    for name, journal in JOURNALS.items():
        catalog.append(
            Source(
                name,
                journal.index,
                "journal",
                journal.owner,
                journal.category,
                journal.attribution,
                13 if journal.attribution == "机构声明" else 7,
                project=journal.repo,
            )
        )
    for name, volume, attribution in RESEARCH_VOLUMES:
        catalog.append(
            Source(
                name,
                RAW + "acl-org/acl-anthology/master/data/xml/" + volume + ".xml",
                "acl",
                "ACL",
                "论文",
                attribution,
                14,
                project=volume,
                sample_bytes=192 * 1024 if volume in PAPER_WINDOWS else 0,
            )
        )
    catalog.append(
        Source(
            "Brave Search",
            "https://api.search.brave.com/res/v1/web/search",
            "search",
            "Brave Search",
            "检索",
            "搜索线索",
            7,
            enabled=False,
        )
    )
    return {s.url: s for s in catalog}


CATALOG = build()
REPOS = {s.name: s.project for s in CATALOG.values() if s.kind in ("github", "atom")}


def describe(src):
    known = CATALOG.get(src["url"])
    if known:
        return known
    return Source(
        src["name"],
        src["url"],
        "custom",
        urlsplit(src["url"]).hostname or "未知来源",
        "自定义",
        "用户订阅",
        min(10, src["trust"] or 7),
        region="未标注",
    )


# A directory link is not a substitute for a working subscription. These labels
# route readers to separately credited discovery channels when an RSS host fails.
RELATED_LABELS = {
    "Google DeepMind": "DeepMind",
    "Microsoft Research": "Microsoft AI",
    "HuggingFace Blog": "Hugging Face",
    "Anthropic": "Anthropic News",
}
ORIGINAL_FEEDS = {s.name for s in PROVIDER_FEEDS}


def lead_source(meta):
    if meta.get("paper_id"):
        return "arXiv · AI"
    label = meta.get("listed_source", "")
    return RELATED_LABELS.get(label, label) if label else ""


# A publication can have its own article host. Do not accept subdomains by suffix
# or infer authorship from the directory's name, a repository owner or a URL path.
ARTICLE_HOSTS = {s.name: {urlsplit(s.url).hostname} for s in PROVIDER_FEEDS}
ARTICLE_HOSTS.update(
    {
        "Microsoft AI": {"blogs.microsoft.com", "www.microsoft.com"},
        "arXiv · AI": {"arxiv.org"},
        "Hacker News": {"news.ycombinator.com"},
        "量子位": {"www.qbitai.com", "qbitai.com"},
        "36氪": {"36kr.com", "www.36kr.com"},
    }
)


def publisher_host(spec, host):
    if spec.kind == "custom" or not host:
        return False
    return host in ARTICLE_HOSTS.get(spec.name, {urlsplit(spec.url).hostname})


def destination(name, url):
    """Compare only the hostname. This is never evidence of article content."""
    if name not in ORIGINAL_FEEDS:
        return {}
    try:
        host = urlsplit(url).hostname
    except (TypeError, ValueError):
        host = None
    same = host in ARTICLE_HOSTS[name]
    return dict(target=name, host=host, matches=same, hint="域名相符" if same else "跳转至其他站点")


# Explicit editorial links to sibling channels, excluding wrappers, forks and
# third-party indexes. Include only the configured publisher's own material.
SIBLING_FEEDS = {
    "OpenAI": ("OpenAI Cookbook", "OpenAI · 公开项目", "OpenAI Codex", "OpenAI Python"),
    "Anthropic News": ("Anthropic Cookbook", "Anthropic · 公开项目", "Claude Code"),
    "Google AI": ("Google Research · 项目", "Gemini CLI"),
    "DeepMind": ("DeepMind · 研究项目",),
    "Microsoft AI": ("微软 · AI 工程", "AutoGen", "ONNX Runtime"),
    "NVIDIA": ("NVIDIA · AI 工程", "TensorRT-LLM"),
    "Hugging Face": ("Transformers", "Candle · Rust"),
}
