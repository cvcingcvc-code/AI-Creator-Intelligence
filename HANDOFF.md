# 项目接手进展（HANDOFF.md）

> 本文件供未来任何 AI 或人接手此项目时，5 分钟了解现状、已经做到哪、下一步该做什么。
> 最后更新：2026-12-12（commit c42bb43）

---

## 1. 项目是什么

AI-Creator-Intelligence —— AI 全球热点研究 + 原创内容创作工作流。

面向普通人，账号定位：
- X：@kiYuanly
- 小红书：小北的AI实验室

定位「AI 学习者与实践者」，不是专家。内容原则：有趣、真实、通俗、专业、有价值、有自己的思考。核心方向：AI Agent / AI Coding / 开源 / 自动化 / 算力 / AI 变现。

---

## 2. 当前状态一句话

**第一阶段的「情报采集→来源验证→评分→深度研究」链路已真实跑通并入库；「内容生成」链路（X 稿/小红书/互动参考/RSI）代码就绪但未完成端到端验证，卡在一个外部阻塞上：LLM 端点余额不足。**

---

## 3. 已完成（有真实产物，非空壳）

| 能力 | 状态 | 产物位置 |
|---|---|---|
| 环境检测 | ✅ PASS | F 盘 56GB、工具链、LLM 端点可用性均已实测 |
| 非 C 盘工作目录 | ✅ | `F:\AI-Creator-Intelligence`（含 venv + 环境重定向）|
| 全球情报采集 | ✅ 143 条 | `research/items.jsonl`（HN/GitHub/HF/arXiv/官方RSS）|
| 来源真实性验证 | ✅ 24/24 VERIFIED | `research/verification.json` |
| 历史去重 | ✅ | `research/dedupe_index.json`（SHA1 指纹，跨天）|
| 选题评分 | ✅ 6维100分制 | `topics/today_pool.json`（10 条，最高 79.4）|
| 深度研究 | ✅ 3 篇 | `knowledge/note-*.md/json`（10 问结构化）|
| 最小实验 E01 | ⚠️ BLOCKED | `experiments/E01/`（脚本可跑，端点余额不足）|
| 代码审计 | ✅ | `CODE_AUDIT_REPORT.md`（18 项问题）|

## 4. 未完成（代码就绪，等端点恢复）

| 待办 | 入口脚本 | 说明 |
|---|---|---|
| X 原创稿 5 篇 + 审核 | `scripts/daily_pipeline.py` | create + review 已写好，未跑 |
| 小红书 1 篇 + 6 图提示词 | 同上 | 同上 |
| 真人互动参考 | 同上 | 同上 |
| RSI 迭代 | `scripts/rsi_iterate.py` | 无真实运营数据时只做结构建议 |
| 重跑 E01 实验 | `scripts/exp_e01_context_noise.py` | 端点恢复后立即重跑 |
| 验收报告 | — | 汇总真实完成情况 |

## 5. 关键阻塞与解决路径

**阻塞：LLM 端点 `api.runcomputer.id` 余额不足（HTTP 402 Insufficient balance）。**

影响：所有需要 LLM 的环节（深研后续、内容生成、审核、RSI）都无法产出。

解决路径（三选一）：
1. 给该端点充值。
2. 换可用端点 —— 在项目根建 `.env`（已被 gitignore，不入库），写入：
   ```
   AICI_LLM_BASE_URL=https://xxx/v1
   AICI_LLM_API_KEY=你的key
   AICI_LLM_MODEL=模型名
   ```
   程序 `client_from_env` 会优先读 `.env`，读不到才回退到本机 WorkBuddy 配置。
3. 之前项目用过 FreeLLMAPI（127.0.0.1:31415），实测已不可达，若重启桌面端可再试。

---

## 6. 目录结构（约定）

```
research/   情报 + 来源 + 去重（JSONL，可 git diff 审计）
knowledge/  知识卡片（note-*.json + .md 成对）
experiments/ 实验（E01 等）
topics/     选题池
drafts/x/   X 稿（待产出）
drafts/xiaohongshu/  小红书稿（待产出）
engagement/ 互动参考（待产出）
published/  人工确认的已发布记录
analytics/  真实运营数据（默认不入库）
reports/    每日报告（待产出）
strategy/   RSI 记录（strategy.md / feedback.json / changelog.md）
logs/       token 用量
src/aici/   核心代码（11 模块）
scripts/    执行脚本（7 个）
```

## 7. 运行方式

```bash
cd /f/AI-Creator-Intelligence        # 或克隆到任意非系统盘
python -m venv .venv
./.venv/Scripts/python.exe -m pip install requests beautifulsoup4 feedparser python-dateutil PyYAML
cp .env.example .env                 # 填入真实 LLM 端点

./.venv/Scripts/python.exe scripts/collect_once.py     # 1. 采集
./.venv/Scripts/python.exe scripts/verify_sources.py   # 2. 验证
./.venv/Scripts/python.exe scripts/build_topics.py     # 3. 选题+深研
./.venv/Scripts/python.exe scripts/daily_pipeline.py   # 4. 内容生成+审核
./.venv/Scripts/python.exe scripts/rsi_iterate.py      # 5. 迭代
```

## 8. 铁律（接手必须遵守）

1. **禁止写入 C 盘**，工作目录必须在 D/E/F 盘。
2. **禁止伪造**：情报、测试结果、热度、运营数据一律真实，拿不到就标 BLOCKED/UNKNOWN。
3. **禁止泄露密钥**：API key 只留在内存/`.env`，绝不提交。
4. **禁止自动发布**：定时任务只研究创作，不自动发帖/评论/点赞。
5. **去重**：同一事件/观点不反复创作（dedupe_index 跨天生效）。
6. **评分诚实**：审核不给面子分，80 分以下退回选题池。

## 9. Git 现状

- 仓库：https://github.com/cvcingcvc-code/AI-Creator-Intelligence
- 分支：main
- 当前 commit：`c42bb43`（本地与远程已同步）
- 历史：`c4f130a`（第一阶段）→ `80c4cf6`（E01）→ `c42bb43`（审计报告）
