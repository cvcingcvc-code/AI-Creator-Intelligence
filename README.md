# AI-Creator-Intelligence

AI 全球热点研究与原创内容创作中心 —— 我的私人 AI 内容研究、技术学习与原创创作工作流。

面向普通人，关注 **AI Agent / AI Coding / 开源 / 自动化工作流 / 硬件算力 / AI 创业**。通过"以教代学"沉淀技术认知、积累原创内容、探索 AI 变现机会。

## 账号定位

- X：[@kiYuanly](https://x.com/kiYuanly)
- 小红书：小北的AI实验室

定位是「AI 学习者与实践者」，不是资深专家。内容原则：有趣、真实、通俗、专业、有价值、有自己的思考。

## 核心能力

真实运行、可审计的流水线（非空壳）：

| 能力 | 实现 | 状态 |
|---|---|---|
| 全球 AI 情报采集 | `scripts/collect_once.py`（HN / GitHub / HF / arXiv / 官方 RSS）| ✅ |
| 来源真实性验证 | `scripts/verify_sources.py`（可达性 + 标题词重合）| ✅ |
| 历史内容去重 | `src/aici/store.py`（SHA1 指纹，跨天生效）| ✅ |
| 选题评分 | `src/aici/scoring.py`（6 维度 100 分制）| ✅ |
| 深度研究 | `scripts/build_topics.py`（10 问结构化，分字段生成防截断）| ✅ |
| X / 小红书创作 | `scripts/daily_pipeline.py`（含独立审核）| 就绪 |
| 内容质量审核 | `src/aici/review.py`（规则硬门槛 + LLM 评审）| ✅ |
| 真人互动参考 | `scripts/daily_pipeline.py` | 就绪 |
| RSI 自我迭代 | `scripts/rsi_iterate.py`（不编造运营数据）| 就绪 |

## 快速开始

```bash
# 1. 克隆（建议放到非系统盘，如 F:\）
git clone https://github.com/cvcingcvc-code/AI-Creator-Intelligence.git

# 2. 创建虚拟环境（Python 3.13+）
cd AI-Creator-Intelligence
python -m venv .venv

# 3. 安装依赖
./.venv/Scripts/python.exe -m pip install requests beautifulsoup4 feedparser python-dateutil PyYAML

# 4. 配置 LLM（复制 .env.example 为 .env 并填入；或让程序从本机 WorkBuddy 配置自动读取）
cp .env.example .env   # Windows: copy .env.example .env

# 5. 跑情报采集
./.venv/Scripts/python.exe scripts/collect_once.py
```

> 注意：本项目强制要求**工作目录位于非系统盘**（D/E/F），禁止写入 C 盘。真实 API Key 只留在本机内存，绝不入库。

## 目录结构

```
research/    原始情报与来源（JSONL，可 git diff 审计）
knowledge/   技术知识卡片（JSON + Markdown）
experiments/ 真实技术实验
topics/      选题池
drafts/x/     X 原创稿（待生成）
drafts/xiaohongshu/  小红书稿
engagement/  真人互动参考
published/   人工确认的已发布记录
analytics/   真实运营数据（默认不入库）
reports/     每日研究报告
strategy/    RSI 迭代记录
logs/        token 用量与执行日志
src/aici/    核心代码
scripts/     执行脚本
```

## 内容状态流转

`待研究 → 研究完成 → 待审核 → 审核通过 → 人工确认已发布 → 已复盘`

## 当前进度（2026-12-12）

第一阶段已完成：环境检测、非 C 盘工作目录、143 条真实情报、24/24 来源验证、3 篇深度研究、选题池与完整代码骨架。X 稿件、小红书、实验、RSI 与验收报告处于「代码就绪、待运行」状态。

## 许可与边界

- 不自动发布，不自动评论/点赞/关注。
- 不虚构情报、测试结果、热度与运营数据。
- 未经证实的传闻只进「待验证情报池」。
