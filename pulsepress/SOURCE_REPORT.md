# 公开来源实测

检测结束于 2026-12-24T05:59:28+08:00。运行 `python verify_sources.py --repeat 2 --markdown SOURCE_REPORT.md` 可重测。使用独立空库，关闭付费搜索，逐轮重新请求。报告只列公开地址、样本链接和汇总。

| 北京时间 | 有条目的订阅 | 主地址 | 备用 | 无匹配 | 失败 | 新增 | 去重 | 情报总数 | 事件总数 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2026-12-24T05:59:13+08:00 | 99/125 | 98 | 1 | 0 | 26 | 758 | 12 | 758 | 733 |
| 2026-12-24T05:59:28+08:00 | 99/125 | 98 | 1 | 0 | 26 | 0 | 770 | 758 | 733 |

## 最近一轮的计数口径

- 按发布主体去重后有 47 个。归并同机构的多个项目与登记渠道，排除目录、聚合、周报和用户订阅。其中 28 个带有最近 30 天的明确发布日期，单有更新时间的记录未计入这项。
- ACL、Anthropic、Apple、BentoML、Browser Use、Cerebras、Cloudflare、Cohere、Comfy Org、EleutherAI、ElevenLabs、FIT2CLOUD、Google、Groq、HKUDS、Hugging Face、InfiniFlow、LangChain、LangGenius、LlamaIndex、MLflow / Databricks、Microsoft、Milvus / Zilliz、Mistral AI、ModelTC、NVIDIA、Ollama、Open WebUI、OpenAI、OpenBMB、OpenDataLab、OpenHands、Pydantic、Qdrant、Replicate、Roboflow、SGLang、Together AI、Ultralytics、Weaviate、vLLM Project、字节跳动、智谱、百度、腾讯、阮一峰、阿里巴巴
- 有效下载主机 6 个。api.github.com（37 个订阅）、crates.io（1 个订阅）、github.com（27 个订阅）、pypi.org（13 个订阅）、raw.githubusercontent.com（20 个订阅）、registry.npmjs.org（1 个订阅）
- 同一网站可以托管多个独立团队的项目。发布主体数量只描述覆盖面，不代表每条消息都经过独立交叉核验。可读取目录也不代表其引用的原文可达。
- 样本链接指向订阅中解析的内容。最后一列单独保留主地址的错误。代理拒绝连接无法说明站点自身的运行状态。单项来源需解析出合格条目才计入可用。

## 逐轮对照

- 第 1 轮未取得可用条目的订阅（按原因统计）为 云代理拒绝 26 个。触发重试 0 个，重试后有数据 0 个。
- 第 2 轮未取得可用条目的订阅（按原因统计）为 云代理拒绝 26 个。触发重试 0 个，重试后有数据 0 个。
  - 相对上轮的状态变化为 无。

## 原有订阅的主地址与备用

本轮主地址有数据 0 个，只有备用可用 1 个，无合格数据 12 个。

仅将实际收到云代理 403 的内置域名列在这里。上游 HTTP 403、限流和空数据分别记录。此次共 14 个。

- blog.google
- blogs.microsoft.com
- blogs.nvidia.com
- deepmind.google
- export.arxiv.org
- hn.algolia.com
- huggingface.co
- openai.com
- rss.arxiv.org
- www.anthropic.com
- www.ithome.com
- www.jiqizhixin.com
- www.producthunt.com
- www.qbitai.com

相关线索来自其他已署名目录，按目标 URL 去重，不计入主地址或备用成功。微软线索来自 Microsoft Research。论文编号指向 arXiv，可能涉及 cs.AI 以外的研究方向。

| 订阅 | 主地址 | 主地址结果 | 备用地址 | 备用结果 | 相比上次 | 相关线索 |
|---|---|---|---|---|---|---:|
| OpenAI | openai.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 3 |
| DeepMind | deepmind.google | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 3 |
| Google AI | blog.google | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 3 |
| Microsoft AI | blogs.microsoft.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 3 |
| NVIDIA | blogs.nvidia.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 3 |
| Hugging Face | huggingface.co | 云代理拒绝 403 | raw.githubusercontent.com | 有数据 200 | 原为云代理拒绝 | 3 |
| arXiv · AI | rss.arxiv.org | 云代理拒绝 403 | export.arxiv.org | 云代理拒绝 403 | 原为云代理拒绝 | 73 |
| Product Hunt | www.producthunt.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 12 |
| IT之家 | www.ithome.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 3 |
| 机器之心 | www.jiqizhixin.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 1 |
| 量子位 | www.qbitai.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 3 |
| Hacker News | hn.algolia.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 3 |
| Anthropic News | www.anthropic.com | 云代理拒绝 403 | — | — | 原为云代理拒绝 | 6 |

## 逐源结果

EMNLP、Findings 和 ACL 的 2026 论文选读仅读取各目录开头 192 KiB，保留前 12 条完整记录，不代表全卷或时间排序。

| 订阅 | 主体 | 类别 | 归属 | 结果 | 读取主机 | HTTP | 毫秒 | 条数 | 最新明确发布日期 | 样本 | 说明 |
|---|---|---|---|---|---|---:|---:|---:|---|---|---|
| [Ollama](https://api.github.com/repos/ollama/ollama/releases?per_page=10) | Ollama | 产品 | 项目发布 | 正常 | api.github.com | 200 | 443 | 10 | 2026-12-19 | [查看](https://github.com/ollama/ollama/releases/tag/v0.40.25) | — |
| [Claude Code](https://api.github.com/repos/anthropics/claude-code/releases?per_page=10) | Anthropic | 产品 | 项目发布 | 正常 | api.github.com | 200 | 455 | 10 | 2026-12-23 | [查看](https://github.com/anthropics/claude-code/releases/tag/v2.1.357) | — |
| [OpenAI Codex](https://api.github.com/repos/openai/codex/releases?per_page=10) | OpenAI | 产品 | 项目发布 | 正常 | api.github.com | 200 | 3409 | 10 | 2026-12-24 | [查看](https://github.com/openai/codex/releases/tag/rust-v0.180.0) | — |
| [vLLM](https://api.github.com/repos/vllm-project/vllm/releases?per_page=10) | vLLM Project | 开源 | 项目发布 | 正常 | api.github.com | 200 | 995 | 10 | 2026-12-08 | [查看](https://github.com/vllm-project/vllm/releases/tag/v0.35.0) | — |
| [Transformers](https://api.github.com/repos/huggingface/transformers/releases?per_page=10) | Hugging Face | 开源 | 项目发布 | 正常 | api.github.com | 200 | 2274 | 10 | 2026-12-11 | [查看](https://github.com/huggingface/transformers/releases/tag/v5.27.1) | — |
| [Gemini CLI](https://api.github.com/repos/google-gemini/gemini-cli/releases?per_page=10) | Google | 产品 | 项目发布 | 正常 | api.github.com | 200 | 334 | 10 | 2026-12-18 | [查看](https://github.com/google-gemini/gemini-cli/releases/tag/v0.76.0-nightly.20261218.gd2cc59adf) | — |
| [OpenAI Python](https://api.github.com/repos/openai/openai-python/releases?per_page=10) | OpenAI | 开源 | 项目发布 | 正常 | api.github.com | 200 | 2730 | 10 | 2026-12-23 | [查看](https://github.com/openai/openai-python/releases/tag/v3.76.1) | — |
| [LangChain](https://api.github.com/repos/langchain-ai/langchain/releases?per_page=10) | LangChain | 开源 | 项目发布 | 正常 | api.github.com | 200 | 497 | 10 | 2026-12-23 | [查看](https://github.com/langchain-ai/langchain/releases/tag/langchain-anthropic%3D%3D1.9.3) | — |
| [AutoGen](https://api.github.com/repos/microsoft/autogen/releases?per_page=10) | Microsoft | 开源 | 项目发布 | 正常 | api.github.com | 200 | 1654 | 10 | 2025-09-30 | [查看](https://github.com/microsoft/autogen/releases/tag/python-v0.7.5) | — |
| [Dify](https://api.github.com/repos/langgenius/dify/releases?per_page=10) | LangGenius | 产品 | 项目发布 | 正常 | api.github.com | 200 | 549 | 10 | 2026-12-11 | [查看](https://github.com/langgenius/dify/releases/tag/1.21.0) | — |
| [OpenAI](https://openai.com/news/rss.xml) | OpenAI | 新闻 | 机构声明 | 失败 | openai.com | 代理 403 | 7 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [DeepMind](https://deepmind.google/blog/rss.xml) | Google | 研究 | 机构声明 | 失败 | deepmind.google | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Google AI](https://blog.google/technology/ai/rss/) | Google | 新闻 | 机构声明 | 失败 | blog.google | 代理 403 | 3 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Microsoft AI](https://blogs.microsoft.com/ai/feed/) | Microsoft | 新闻 | 机构声明 | 失败 | blogs.microsoft.com | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [NVIDIA](https://blogs.nvidia.com/feed/) | NVIDIA | 产业 | 机构声明 | 失败 | blogs.nvidia.com | 代理 403 | 3 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Hugging Face](https://huggingface.co/blog/feed.xml) | Hugging Face | 研究 | 机构声明 | 备用可用 | raw.githubusercontent.com | 200 | 211 | 5 | 2026-12-18 | [查看](https://huggingface.co/blog/qwen4-harness-adapters) | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [arXiv · AI](https://rss.arxiv.org/rss/cs.AI) | arXiv | 论文 | 预印本 | 失败 | export.arxiv.org | 代理 403 | 9 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Product Hunt](https://www.producthunt.com/feed) | Product Hunt | 产品 | 产品目录 | 失败 | www.producthunt.com | 代理 403 | 3 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [IT之家](https://www.ithome.com/rss/) | IT之家 | 新闻 | 媒体报道 | 失败 | www.ithome.com | 代理 403 | 8 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [机器之心](https://www.jiqizhixin.com/rss) | 机器之心 | 新闻 | 媒体报道 | 失败 | www.jiqizhixin.com | 代理 403 | 5 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [量子位](https://www.qbitai.com/feed) | 量子位 | 新闻 | 媒体报道 | 失败 | www.qbitai.com | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Hacker News](https://hn.algolia.com/api/v1/search?query=LLM&tags=story) | Hacker News | 社区 | 社区线索 | 失败 | hn.algolia.com | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Anthropic News](https://www.anthropic.com/news) | Anthropic | 新闻 | 机构声明 | 失败 | www.anthropic.com | 代理 403 | 3 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [ComfyUI](https://api.github.com/repos/Comfy-Org/ComfyUI/releases?per_page=6) | Comfy Org | 产品 | 项目发布 | 正常 | api.github.com | 200 | 1503 | 6 | 2026-12-15 | [查看](https://github.com/Comfy-Org/ComfyUI/releases/tag/v0.49.0) | — |
| [llama.cpp](https://github.com/ggml-org/llama.cpp/releases.atom) | Hugging Face | 开源 | 项目发布 | 正常 | github.com | 200 | 3134 | 6 | — | [查看](https://github.com/ggml-org/llama.cpp/releases/tag/b13672) | — |
| [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR/releases.atom) | 百度 | 产业 | 项目发布 | 正常 | github.com | 200 | 335 | 6 | — | [查看](https://github.com/PaddlePaddle/PaddleOCR/releases/tag/v3.8.0) | — |
| [SGLang](https://api.github.com/repos/sgl-project/sglang/releases?per_page=6) | SGLang | 开源 | 项目发布 | 正常 | api.github.com | 200 | 1020 | 6 | 2026-12-22 | [查看](https://github.com/sgl-project/sglang/releases/tag/v1.0.1) | — |
| [TensorRT-LLM](https://github.com/NVIDIA/TensorRT-LLM/releases.atom) | NVIDIA | 产业 | 项目发布 | 正常 | github.com | 200 | 2818 | 6 | — | [查看](https://github.com/NVIDIA/TensorRT-LLM/releases/tag/v1.4.0rc8) | — |
| [LlamaIndex](https://github.com/run-llama/llama_index/releases.atom) | LlamaIndex | 开源 | 项目发布 | 正常 | github.com | 200 | 3459 | 6 | — | [查看](https://github.com/run-llama/llama_index/releases/tag/v0.14.26) | — |
| [MLflow](https://github.com/mlflow/mlflow/releases.atom) | MLflow / Databricks | 产业 | 项目发布 | 正常 | github.com | 200 | 3172 | 6 | — | [查看](https://github.com/mlflow/mlflow/releases/tag/model-catalog%2Flatest) | — |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime/releases.atom) | Microsoft | 产业 | 项目发布 | 正常 | github.com | 200 | 3002 | 6 | — | [查看](https://github.com/microsoft/onnxruntime/releases/tag/plugin-ep-webgpu%2Fv0.6.0) | — |
| [Milvus](https://api.github.com/repos/milvus-io/milvus/releases?per_page=6) | Milvus / Zilliz | 产业 | 项目发布 | 正常 | api.github.com | 200 | 487 | 6 | 2026-12-16 | [查看](https://github.com/milvus-io/milvus/releases/tag/v3.0.8) | — |
| [Qdrant](https://api.github.com/repos/qdrant/qdrant/releases?per_page=6) | Qdrant | 产业 | 项目发布 | 正常 | api.github.com | 200 | 556 | 6 | 2026-12-22 | [查看](https://github.com/qdrant/qdrant/releases/tag/v1.21.0) | — |
| [Weaviate](https://github.com/weaviate/weaviate/releases.atom) | Weaviate | 产业 | 项目发布 | 正常 | github.com | 200 | 998 | 6 | — | [查看](https://github.com/weaviate/weaviate/releases/tag/v1.38.26) | — |
| [MLX](https://api.github.com/repos/ml-explore/mlx/releases?per_page=6) | Apple | 开源 | 项目发布 | 正常 | api.github.com | 200 | 383 | 6 | 2026-12-18 | [查看](https://github.com/ml-explore/mlx/releases/tag/v0.33.0) | — |
| [Open WebUI](https://api.github.com/repos/open-webui/open-webui/releases?per_page=6) | Open WebUI | 产品 | 项目发布 | 正常 | api.github.com | 200 | 483 | 6 | 2026-12-19 | [查看](https://github.com/open-webui/open-webui/releases/tag/v0.14.3) | — |
| [Browser Use](https://github.com/browser-use/browser-use/releases.atom) | Browser Use | 产品 | 项目发布 | 正常 | github.com | 200 | 240 | 6 | — | [查看](https://github.com/browser-use/browser-use/releases/tag/1.0.12) | — |
| [AgentScope](https://github.com/agentscope-ai/agentscope/releases.atom) | 阿里巴巴 | 开源 | 项目发布 | 正常 | github.com | 200 | 368 | 6 | — | [查看](https://github.com/agentscope-ai/agentscope/releases/tag/v2.0.13) | — |
| [LM Evaluation Harness](https://github.com/EleutherAI/lm-evaluation-harness/releases.atom) | EleutherAI | 研究 | 项目发布 | 正常 | github.com | 200 | 1173 | 6 | — | [查看](https://github.com/EleutherAI/lm-evaluation-harness/releases/tag/v0.4.13) | — |
| [MinerU](https://api.github.com/repos/opendatalab/MinerU/releases?per_page=6) | OpenDataLab | 产品 | 项目发布 | 正常 | api.github.com | 200 | 396 | 6 | 2026-12-13 | [查看](https://github.com/opendatalab/MinerU/releases/tag/mineru-4.4.6-released) | — |
| [FunASR](https://api.github.com/repos/modelscope/FunASR/releases?per_page=6) | 阿里巴巴 | 开源 | 项目发布 | 正常 | api.github.com | 200 | 540 | 6 | 2026-12-23 | [查看](https://github.com/modelscope/FunASR/releases/tag/runtime-onnx-v0.4.13) | — |
| [WeKnora](https://api.github.com/repos/Tencent/WeKnora/releases?per_page=6) | 腾讯 | 产品 | 项目发布 | 正常 | api.github.com | 200 | 606 | 6 | 2026-11-24 | [查看](https://github.com/Tencent/WeKnora/releases/tag/v0.9.1) | — |
| [RAGFlow](https://api.github.com/repos/infiniflow/ragflow/releases?per_page=6) | InfiniFlow | 产业 | 项目发布 | 正常 | api.github.com | 200 | 941 | 6 | 2026-12-07 | [查看](https://github.com/infiniflow/ragflow/releases/tag/nightly) | — |
| [LightRAG](https://github.com/HKUDS/LightRAG/releases.atom) | HKUDS | 研究 | 项目发布 | 正常 | github.com | 200 | 2227 | 6 | — | [查看](https://github.com/HKUDS/LightRAG/releases/tag/v1.5.9rc2) | — |
| [DeerFlow](https://github.com/bytedance/deer-flow/releases.atom) | 字节跳动 | 开源 | 项目发布 | 正常 | github.com | 200 | 2134 | 6 | — | [查看](https://github.com/bytedance/deer-flow/releases/tag/v2.2.0) | — |
| [Spring AI Alibaba](https://github.com/alibaba/spring-ai-alibaba/releases.atom) | 阿里巴巴 | 产业 | 项目发布 | 正常 | github.com | 200 | 1680 | 6 | — | [查看](https://github.com/alibaba/spring-ai-alibaba/releases/tag/v2.1.0.1) | — |
| [MaxKB](https://github.com/1Panel-dev/MaxKB/releases.atom) | FIT2CLOUD | 产品 | 项目发布 | 正常 | github.com | 200 | 1822 | 6 | — | [查看](https://github.com/1Panel-dev/MaxKB/releases/tag/v2.10.11-lts) | — |
| [LeRobot](https://api.github.com/repos/huggingface/lerobot/releases?per_page=6) | Hugging Face | 开源 | 项目发布 | 正常 | api.github.com | 200 | 395 | 6 | 2026-12-10 | [查看](https://github.com/huggingface/lerobot/releases/tag/v0.7.1) | — |
| [Isaac Lab](https://api.github.com/repos/isaac-sim/IsaacLab/releases?per_page=6) | NVIDIA | 产业 | 项目发布 | 正常 | api.github.com | 200 | 445 | 6 | 2026-12-20 | [查看](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.1.0) | — |
| [MuJoCo](https://github.com/google-deepmind/mujoco/releases.atom) | Google | 研究 | 项目发布 | 正常 | github.com | 200 | 879 | 6 | — | [查看](https://github.com/google-deepmind/mujoco/releases/tag/4.2.0) | — |
| [Supervision](https://api.github.com/repos/roboflow/supervision/releases?per_page=6) | Roboflow | 开源 | 项目发布 | 正常 | api.github.com | 200 | 638 | 6 | 2026-12-22 | [查看](https://github.com/roboflow/supervision/releases/tag/0.34.2) | — |
| [Ultralytics](https://api.github.com/repos/ultralytics/ultralytics/releases?per_page=6) | Ultralytics | 产业 | 项目发布 | 正常 | api.github.com | 200 | 465 | 6 | 2026-12-23 | [查看](https://github.com/ultralytics/ultralytics/releases/tag/v8.4.254) | — |
| [Transformers.js](https://github.com/huggingface/transformers.js/releases.atom) | Hugging Face | 开源 | 项目发布 | 正常 | github.com | 200 | 792 | 6 | — | [查看](https://github.com/huggingface/transformers.js/releases/tag/4.3.2) | — |
| [OpenHands](https://github.com/OpenHands/OpenHands/releases.atom) | OpenHands | 产品 | 项目发布 | 正常 | github.com | 200 | 900 | 6 | — | [查看](https://github.com/OpenHands/OpenHands/releases/tag/v1.59.0) | — |
| [Mistral AI SDK](https://pypi.org/rss/project/mistralai/releases.xml) | Mistral AI | 产品 | 发行登记 | 正常 | pypi.org | 200 | 41 | 4 | 2026-12-22 | [查看](https://pypi.org/project/mistralai/3.14.0) | — |
| [Cohere SDK](https://pypi.org/rss/project/cohere/releases.xml) | Cohere | 产品 | 发行登记 | 正常 | pypi.org | 200 | 43 | 4 | 2026-12-16 | [查看](https://pypi.org/project/cohere/7.4.0) | — |
| [Groq SDK](https://pypi.org/rss/project/groq/releases.xml) | Groq | 产品 | 发行登记 | 正常 | pypi.org | 200 | 50 | 4 | 2026-08-26 | [查看](https://pypi.org/project/groq/1.7.0) | — |
| [Cerebras SDK](https://pypi.org/rss/project/cerebras-cloud-sdk/releases.xml) | Cerebras | 产品 | 发行登记 | 正常 | pypi.org | 200 | 45 | 4 | 2026-11-26 | [查看](https://pypi.org/project/cerebras-cloud-sdk/2.0.0) | — |
| [Together SDK](https://pypi.org/rss/project/together/releases.xml) | Together AI | 产品 | 发行登记 | 正常 | pypi.org | 200 | 74 | 4 | 2026-12-12 | [查看](https://pypi.org/project/together/3.7.0) | — |
| [Replicate SDK](https://pypi.org/rss/project/replicate/releases.xml) | Replicate | 产品 | 发行登记 | 正常 | pypi.org | 200 | 73 | 4 | 2025-12-19 | [查看](https://pypi.org/project/replicate/2.0.0b4) | — |
| [ElevenLabs SDK](https://pypi.org/rss/project/elevenlabs/releases.xml) | ElevenLabs | 产品 | 发行登记 | 正常 | pypi.org | 200 | 80 | 4 | 2026-12-22 | [查看](https://pypi.org/project/elevenlabs/2.86.0) | — |
| [Pydantic AI](https://pypi.org/rss/project/pydantic-ai/releases.xml) | Pydantic | 产品 | 发行登记 | 正常 | pypi.org | 200 | 52 | 4 | 2026-12-23 | [查看](https://pypi.org/project/pydantic-ai/2.84.0) | — |
| [BentoML](https://pypi.org/rss/project/bentoml/releases.xml) | BentoML | 产品 | 发行登记 | 正常 | pypi.org | 200 | 72 | 4 | 2026-10-24 | [查看](https://pypi.org/project/bentoml/1.4.40) | — |
| [LlamaIndex · PyPI](https://pypi.org/rss/project/llama-index/releases.xml) | LlamaIndex | 产品 | 发行登记 | 正常 | pypi.org | 200 | 54 | 4 | 2026-11-14 | [查看](https://pypi.org/project/llama-index/0.14.26) | — |
| [OpenAI Python · PyPI](https://pypi.org/rss/project/openai/releases.xml) | OpenAI | 产品 | 发行登记 | 正常 | pypi.org | 200 | 75 | 4 | 2026-12-23 | [查看](https://pypi.org/project/openai/3.76.1) | — |
| [Transformers · PyPI](https://pypi.org/rss/project/transformers/releases.xml) | Hugging Face | 产品 | 发行登记 | 正常 | pypi.org | 200 | 60 | 4 | 2026-12-11 | [查看](https://pypi.org/project/transformers/5.27.1) | — |
| [vLLM · PyPI](https://pypi.org/rss/project/vllm/releases.xml) | vLLM Project | 产品 | 发行登记 | 正常 | pypi.org | 200 | 84 | 4 | 2026-12-08 | [查看](https://pypi.org/project/vllm/0.35.0) | — |
| [DeepMind · 研究项目](https://api.github.com/orgs/google-deepmind/repos?type=public&sort=pushed&direction=desc&per_page=30) | Google | 研究 | 机构项目 | 正常 | api.github.com | 200 | 810 | 6 | — | [查看](https://github.com/google-deepmind/gbench) | — |
| [Google Research · 项目](https://api.github.com/orgs/google-research/repos?type=public&sort=created&direction=desc&per_page=30) | Google | 研究 | 机构项目 | 正常 | api.github.com | 200 | 1011 | 4 | — | [查看](https://github.com/google-research/x-as-policies) | — |
| [微软 · AI 工程](https://api.github.com/orgs/microsoft/repos?type=public&sort=created&direction=desc&per_page=30) | Microsoft | 产业 | 机构项目 | 正常 | api.github.com | 200 | 2866 | 6 | — | [查看](https://github.com/microsoft/customer-innovation) | — |
| [NVIDIA · AI 工程](https://api.github.com/orgs/NVIDIA/repos?type=public&sort=created&direction=desc&per_page=30) | NVIDIA | 产业 | 机构项目 | 正常 | api.github.com | 200 | 1734 | 6 | — | [查看](https://github.com/NVIDIA/aslo) | — |
| [OpenAI · 公开项目](https://api.github.com/orgs/openai/repos?type=public&sort=created&direction=desc&per_page=30) | OpenAI | 研究 | 机构项目 | 正常 | api.github.com | 200 | 2080 | 6 | — | [查看](https://github.com/openai/textgrain) | — |
| [Anthropic · 公开项目](https://api.github.com/orgs/anthropics/repos?type=public&sort=created&direction=desc&per_page=30) | Anthropic | 研究 | 机构项目 | 正常 | api.github.com | 200 | 824 | 6 | — | [查看](https://github.com/anthropics/multi-agent-political-economy) | — |
| [Agents Radar · 产品与机构](https://raw.githubusercontent.com/duanyytop/agents-radar/master/manifest.json) | Agents Radar | 产品 | 聚合线索 | 正常 | raw.githubusercontent.com | 200 | 114 | 21 | — | [查看](https://www.producthunt.com/products/raycast) | — |
| [AI Search · 新闻索引](https://raw.githubusercontent.com/Jackychen-12/AI-Search/main/data/items.json) | AI Search | 新闻 | 聚合线索 | 正常 | raw.githubusercontent.com | 200 | 52 | 55 | — | [查看](https://www.ithome.com/1/046/073.htm) | — |
| [Anthropic Cookbook](https://raw.githubusercontent.com/anthropics/anthropic-cookbook/main/registry.yaml) | Anthropic | 产品 | 官方教程 | 正常 | raw.githubusercontent.com | 200 | 34 | 15 | 2026-12-07 | [查看](https://github.com/anthropics/anthropic-cookbook/blob/main/managed_agents/CMA_review_pull_requests.ipynb) | — |
| [ACL Anthology · AACL 2026](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2026.aacl.xml) | ACL | 论文 | 会议论文 | 正常 | raw.githubusercontent.com | 200 | 136 | 20 | — | [查看](https://aclanthology.org/2026.aacl-long.1) | — |
| [AI Safety HOT](https://raw.githubusercontent.com/wuyoscar/AISafetyHot/main/status.json) | AI Safety HOT | 论文 | 论文索引 | 正常 | raw.githubusercontent.com | 200 | 114 | 8 | — | [查看](https://arxiv.org/abs/2612.35873) | — |
| [多模态研究索引](https://raw.githubusercontent.com/RowanSu/MultimodalAIHot-Hub/main/status.json) | MultimodalAIHot | 论文 | 论文索引 | 正常 | raw.githubusercontent.com | 200 | 106 | 12 | — | [查看](https://arxiv.org/abs/2612.36454) | — |
| [OpenAI Cookbook](https://raw.githubusercontent.com/openai/openai-cookbook/main/registry.yaml) | OpenAI | 产品 | 官方教程 | 正常 | raw.githubusercontent.com | 200 | 47 | 15 | 2026-12-18 | [查看](https://github.com/openai/openai-cookbook/blob/main/examples/gpt_live_guardrails/gpt_live_guardrails.ipynb) | — |
| [DAIR.AI 论文周报](https://raw.githubusercontent.com/dair-ai/ML-Papers-of-the-Week/main/README.md) | DAIR.AI | 论文 | 论文导读 | 正常 | raw.githubusercontent.com | 200 | 79 | 18 | — | [查看](https://academy.dair.ai/papers/do-we-need-specialized-prompt-optimizers-anymore-a-prompt-harness-for-turning-co-2612.22663) | — |
| [CV 论文索引](https://raw.githubusercontent.com/Vincentqyw/cv-arxiv-daily/main/README.md) | CV arXiv Daily | 论文 | 论文索引 | 正常 | raw.githubusercontent.com | 200 | 46 | 15 | — | [查看](https://arxiv.org/abs/2612.30215) | — |
| [每日论文索引](https://raw.githubusercontent.com/AtharvaDomale/Daily-HuggingFace-AI-Papers/main/data/latest.json) | Daily HF AI Papers | 论文 | 论文索引 | 正常 | raw.githubusercontent.com | 200 | 32 | 17 | — | [查看](https://arxiv.org/abs/2612.35593) | — |
| [具身智能周刊](https://raw.githubusercontent.com/kingdream-cn/embodied-ai-weekly/main/README.md) | 具身智能周刊 | 产业 | 行业周刊 | 正常 | raw.githubusercontent.com | 200 | 103 | 11 | — | [查看](https://www.miit.gov.cn/jgsj/kjs/wjfb/art/2026/art_07ac797da30e4e739883264e1f5e65be.html) | — |
| [科技爱好者周刊](https://raw.githubusercontent.com/ruanyf/weekly/master/README.md) | 阮一峰 | 新闻 | 作者评论 | 正常 | raw.githubusercontent.com | 200 | 133 | 1 | — | [查看](https://github.com/ruanyf/weekly/blob/master/docs/issue-422.md) | — |
| [Agents Radar](https://raw.githubusercontent.com/duanyytop/agents-radar/master/feed.xml) | Agents Radar | 新闻 | 聚合线索 | 正常 | raw.githubusercontent.com | 200 | 444 | 12 | 2026-12-23 | [查看](https://duanyytop.github.io/agents-radar#2026-12-23/ai-cli) | — |
| [Claude Code · npm](https://registry.npmjs.org/@anthropic-ai%2Fclaude-code) | Anthropic | 产品 | 发行登记 | 正常 | registry.npmjs.org | 200 | 425 | 8 | 2026-12-23 | [查看](https://www.npmjs.com/package/@anthropic-ai/claude-code/v/2.1.357) | — |
| [Candle · Rust](https://crates.io/api/v1/crates/candle-core) | Hugging Face | 开源 | 发行登记 | 正常 | crates.io | 200 | 279 | 8 | 2026-10-31 | [查看](https://crates.io/crates/candle-core/0.11.1) | — |
| [MiniCPM · 项目动态](https://github.com/OpenBMB/MiniCPM-o/commits/main/README_zh.md.atom) | OpenBMB | 产品 | 机构声明 | 正常 | github.com | 200 | 164 | 6 | — | [查看](https://github.com/OpenBMB/MiniCPM-o/blob/8d312b75aca6bc913717a15c08832d866511647b/README_zh.md?plain=1#L21) | — |
| [DiffSynth · 项目动态](https://github.com/modelscope/DiffSynth-Studio/commits/main/README_zh.md.atom) | 阿里巴巴 | 开源 | 机构声明 | 正常 | github.com | 200 | 145 | 6 | — | [查看](https://github.com/modelscope/DiffSynth-Studio/blob/7e0e5171c47404a6d1fc26f994253f7bd1adf2f3/README_zh.md?plain=1#L44) | — |
| [ms-swift · 项目动态](https://github.com/modelscope/ms-swift/commits/main/README_CN.md.atom) | 阿里巴巴 | 开源 | 机构声明 | 正常 | github.com | 200 | 352 | 6 | — | [查看](https://github.com/modelscope/ms-swift/blob/cea9f057905cd8ee30b17dbaf35cb4f32f747816/README_CN.md?plain=1#L200) | — |
| [PaddleOCR · 项目动态](https://github.com/PaddlePaddle/PaddleOCR/commits/main/readme/README_cn.md.atom) | 百度 | 产业 | 机构声明 | 正常 | github.com | 200 | 197 | 6 | — | [查看](https://github.com/PaddlePaddle/PaddleOCR/blob/5cf92330404ea5860077b488557bdce2268e980e/readme/README_cn.md?plain=1#L64) | — |
| [LightX2V · 项目动态](https://github.com/ModelTC/LightX2V/commits/main/README_zh.md.atom) | ModelTC | 产业 | 机构声明 | 正常 | github.com | 200 | 429 | 6 | — | [查看](https://github.com/ModelTC/LightX2V/blob/ce748eb37c99e2fd6c74c623633fdeaad4d069b9/README_zh.md?plain=1#L51) | — |
| [Qwen-Agent · 项目动态](https://github.com/QwenLM/Qwen-Agent/commits/main/README_CN.md.atom) | 阿里巴巴 | 产品 | 机构声明 | 正常 | github.com | 200 | 141 | 6 | — | [查看](https://github.com/QwenLM/Qwen-Agent/blob/6f5acff74778592f7b82858da7947b78e6100b92/README_CN.md?plain=1#L35) | — |
| [GLM-OCR · 项目动态](https://github.com/zai-org/GLM-OCR/commits/main/README_zh.md.atom) | 智谱 | 产品 | 机构声明 | 正常 | github.com | 200 | 183 | 3 | — | [查看](https://github.com/zai-org/GLM-OCR/blob/a294f412bac23d7852d6d7dc7626366f47e1d6b7/README_zh.md?plain=1#L32) | — |
| [UltraRAG · 项目动态](https://github.com/OpenBMB/UltraRAG/commits/main/docs/README_zh.md.atom) | OpenBMB | 研究 | 机构声明 | 正常 | github.com | 200 | 222 | 6 | — | [查看](https://github.com/OpenBMB/UltraRAG/blob/a9c82a190ccdfee0fa144da7d4f9f63e1c7897c8/docs/README_zh.md?plain=1#L33) | — |
| [AI-Trader · 项目动态](https://github.com/HKUDS/AI-Trader/commits/main/README_ZH.md.atom) | HKUDS | 研究 | 机构声明 | 正常 | github.com | 200 | 226 | 6 | — | [查看](https://github.com/HKUDS/AI-Trader/blob/011f8913b3076ddf59400a1225062b095b7d9868/README_ZH.md?plain=1#L40) | — |
| [RAGFlow · 项目动态](https://github.com/infiniflow/ragflow/commits/main/README_zh.md.atom) | InfiniFlow | 产业 | 机构声明 | 正常 | github.com | 200 | 152 | 6 | — | [查看](https://github.com/infiniflow/ragflow/blob/43ee1ef65c11b15f6979c7a487fed7cc47a3da98/README_zh.md?plain=1#L89) | — |
| [MIT News · AI](https://news.mit.edu/rss/topic/artificial-intelligence2) | MIT | 研究 | 机构声明 | 失败 | news.mit.edu | 代理 403 | 9 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [TechCrunch AI](https://techcrunch.com/category/artificial-intelligence/feed/) | TechCrunch | 新闻 | 媒体报道 | 失败 | techcrunch.com | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [IEEE Spectrum AI](https://spectrum.ieee.org/feeds/topic/artificial-intelligence.rss) | IEEE | 产业 | 媒体报道 | 失败 | spectrum.ieee.org | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [VentureBeat AI](https://venturebeat.com/category/ai/feed/) | VentureBeat | 产业 | 媒体报道 | 失败 | venturebeat.com | 代理 403 | 5 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [The Verge AI](https://www.theverge.com/rss/ai-artificial-intelligence/index.xml) | Vox Media | 新闻 | 媒体报道 | 失败 | www.theverge.com | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Google Research](https://research.google/blog/rss/) | Google | 研究 | 机构声明 | 失败 | research.google | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [GitHub AI & ML](https://github.blog/ai-and-ml/feed/) | Microsoft | 开源 | 机构声明 | 失败 | github.blog | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Simon Willison](https://simonwillison.net/tags/ai/atom/everything/) | Simon Willison | 社区 | 作者评论 | 失败 | simonwillison.net | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [MIT Technology Review](https://www.technologyreview.com/topic/artificial-intelligence/feed/) | MIT | 产业 | 媒体报道 | 失败 | www.technologyreview.com | 代理 403 | 5 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Microsoft Research](https://www.microsoft.com/en-us/research/feed/) | Microsoft | 研究 | 机构声明 | 失败 | www.microsoft.com | 代理 403 | 5 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [36氪](https://36kr.com/feed) | 36氪 | 产业 | 媒体报道 | 失败 | 36kr.com | 代理 403 | 4 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [雷峰网](https://www.leiphone.com/feed) | 雷峰网 | 产业 | 媒体报道 | 失败 | www.leiphone.com | 代理 403 | 5 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [Apple ML Research](https://machinelearning.apple.com/rss.xml) | Apple | 研究 | 机构声明 | 失败 | machinelearning.apple.com | 代理 403 | 6 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [MarkTechPost](https://www.marktechpost.com/feed/) | MarkTechPost | 新闻 | 媒体报道 | 失败 | www.marktechpost.com | 代理 403 | 5 | 0 | — | — | 代理拒绝连接 (403)，请检查云网络允许域名 |
| [vLLM 技术博客](https://api.github.com/repos/vllm-project/vllm-project.github.io/contents/_posts) | vLLM Project | 研究 | 机构声明 | 正常 | api.github.com | 200 | 428 | 4 | 2026-12-21 | [查看](https://github.com/vllm-project/vllm-project.github.io/blob/main/_posts/2026-12-23-glm54-day0.md) | — |
| [Smol.AI 日报](https://api.github.com/repos/smol-ai/ainews-web-2025/contents/src/content/issues) | Smol.AI | 新闻 | 聚合线索 | 正常 | api.github.com | 200 | 1111 | 4 | — | [查看](https://github.com/smol-ai/ainews-web-2025/blob/main/src/content/issues/26-12-22-anthropic-metr-audit.md) | — |
| [Cloudflare · AI Gateway](https://api.github.com/repos/cloudflare/cloudflare-docs/contents/src/content/changelog/ai-gateway) | Cloudflare | 产业 | 机构声明 | 正常 | api.github.com | 200 | 434 | 4 | 2026-12-18 | [查看](https://github.com/cloudflare/cloudflare-docs/blob/production/src/content/changelog/ai-gateway/2026-12-18-gateway-scoped-tokens.mdx) | — |
| [Cloudflare · AI Search](https://api.github.com/repos/cloudflare/cloudflare-docs/contents/src/content/changelog/ai-search) | Cloudflare | 产品 | 机构声明 | 正常 | api.github.com | 200 | 601 | 4 | 2026-12-11 | [查看](https://github.com/cloudflare/cloudflare-docs/blob/production/src/content/changelog/ai-search/2026-12-11-search-for-agents-api.mdx) | — |
| [Cloudflare · Agents SDK](https://api.github.com/repos/cloudflare/cloudflare-docs/contents/src/content/changelog/agents) | Cloudflare | 开源 | 机构声明 | 正常 | api.github.com | 200 | 969 | 4 | 2026-12-22 | [查看](https://github.com/cloudflare/cloudflare-docs/blob/production/src/content/changelog/agents/2026-12-22-pi-harness-pi-1-11.mdx) | — |
| [Cloudflare · Workers AI](https://api.github.com/repos/cloudflare/cloudflare-docs/contents/src/content/changelog/workers-ai) | Cloudflare | 产业 | 机构声明 | 正常 | api.github.com | 200 | 907 | 4 | 2026-12-14 | [查看](https://github.com/cloudflare/cloudflare-docs/blob/production/src/content/changelog/workers-ai/2026-12-14-deepseek-v4.1-flash-1214-workers-ai.mdx) | — |
| [Cloudflare · Vectorize](https://api.github.com/repos/cloudflare/cloudflare-docs/contents/src/content/changelog/vectorize) | Cloudflare | 产品 | 机构声明 | 正常 | api.github.com | 200 | 820 | 4 | 2026-08-04 | [查看](https://github.com/cloudflare/cloudflare-docs/blob/production/src/content/changelog/vectorize/2026-08-04-index-capacity-20-million.mdx) | — |
| [EMNLP · 2026 论文选读](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2026.emnlp.xml) | ACL | 论文 | 会议论文 | 正常 | raw.githubusercontent.com | 200 | 83 | 12 | — | [查看](https://aclanthology.org/2026.emnlp-main.1) | — |
| [Findings · 2026 论文选读](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2026.findings.xml) | ACL | 论文 | 会议论文 | 正常 | raw.githubusercontent.com | 200 | 82 | 12 | — | [查看](https://aclanthology.org/2026.findings-eacl.1) | — |
| [ACL · 2026 论文选读](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2026.acl.xml) | ACL | 论文 | 会议论文 | 正常 | raw.githubusercontent.com | 200 | 140 | 12 | — | [查看](https://aclanthology.org/2026.acl-long.1) | — |
| [TACL · 2026](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2026.tacl.xml) | ACL | 论文 | 期刊论文 | 正常 | raw.githubusercontent.com | 200 | 225 | 12 | — | [查看](https://aclanthology.org/2026.tacl-1.132) | — |
| [Computational Linguistics · 2026](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2026.cl.xml) | ACL | 论文 | 期刊论文 | 正常 | raw.githubusercontent.com | 200 | 46 | 12 | — | [查看](https://aclanthology.org/2026.cl-3.12) | — |
| [WMT · 2026](https://raw.githubusercontent.com/acl-org/acl-anthology/master/data/xml/2026.wmt.xml) | ACL | 论文 | 会议论文 | 正常 | raw.githubusercontent.com | 200 | 63 | 12 | — | [查看](https://aclanthology.org/2026.wmt-main.214) | — |
