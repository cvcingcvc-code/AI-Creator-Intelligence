# 开发交接

仅在 codex/pulsepress 分支、pulsepress 目录迭代。确认 git status 和 HEAD，先读 AGENTS.md。不要改根项目、main 或自动合并。

## 重启与复测

1. 按 README 准备 Python 3.12 与字体，执行 `.venv/bin/python main.py`。检查 /api/state 和中文首页，端口默认 8765。
2. 执行 `.venv/bin/python -m unittest discover -s tests -v`。用具备 Playwright、Pillow、Chromium 的 Python 执行 `python tests/browser.py`。联网测试有真实数量门槛，独立启动临时数据库和随机端口。
3. 改动涉及数据时先 `.venv/bin/python backup.py save`。备份和测试产物不得加入 Git。
4. 优先看「自动化任务」日志和「全球热点雷达」每个来源的最近错误。检查配置开关与费用上限，禁用付费的状态也必须能从头跑通。
5. Git 推送仅允许 `git push origin HEAD:refs/heads/codex/pulsepress`，不强推。若云环境固定在旧 SHA，先核对远端头与工作区差异。

## V0.2 情报阶段

- 迁移 003 已在 002 副本上重复启动，保留已有内容。采集由 catalog、webread、channels、ingest 和 correlate 分工。证据与评分分别见 evidence、scoring。
- 实际来源清单见 [SOURCE_REPORT.md](SOURCE_REPORT.md)。`python verify_sources.py --repeat 2` 使用临时空库，默认要求 15 个不同发布主体。检查工作区时避免把 .env、导出或测试数据加入索引。
- 网络受限时逐个看「全球热点雷达 → 信息源管理 → 详情」，区分代理拒绝、上游拒绝、限流、无匹配和官方备用。更改网络策略并应用到实例后才可确认直连恢复。

## 模型实测

迁移 004 增加 model_checks 和 model_calls，配置步骤见 [MODEL_GUIDE.md](MODEL_GUIDE.md)。默认回归清空所有角色的主配置与备用配置，避免读取本机密钥。对已安装、确认无费用的本机兼容服务可追加 `python tests/local_inference.py --url http://127.0.0.1:11434/v1 --model 已安装型号`，不要传公网地址或密钥。此命令在临时数据库测试短文、审核、检测与手动切换，不启用外部服务。

## 写作与 V0.3

先读 [WRITING.md](WRITING.md)，用 `python verify_writing.py` 检查从最新情报构建的双平台文稿。需要实测固定来源快照的多日重复保护时可加 `--replay 6`，只在临时库推进测试时钟，研究步骤仍会发出公开请求。迁移 005 包括模型操作键、写作依据和审核记录。本机模型可用时给上述 local_inference.py 追加 --author，用真实来源验证两篇自动写稿、审核和补跑。迁移 006 增加逐项核对，详见 verification.py 和 tests/test_fact_checks.py。段落改写在 writing/revisions.py 与 static/revisions.js 中。快速界面测试运行 python tests/browser_offline.py，只允许隔离临时目录和合成样本。--author 现在还会发起一次本机选段润色。迁移 007 为新版本保留配图参数，旧库只对升级时的当前版本拍快照。参考 draft_history.py、static/history.js 与 tests/test_gallery.py。不要删除早期版本使用的 PNG。迁移 008 为新版配图存主题和图形，artwork/ 需随 Docker、Windows 包一起部署。保留 visuals.classic 的兼容路径。tests/test_artwork.py 检查每个专题的排版。下一步处理长期供稿。文件变动后须检查 Dockerfile 与 .dockerignore 仍包含所有运行资源。

## 历史检索

全文搜索见 archive.py。向量批次和查询分别检查外发许可、服务指纹、单价和当前预算。不要让普通检索、刷新或调度自动发起建索引请求。模型调用前复核完整端点配置。用 [optional/README.md](optional/README.md) 启动本机 BGE 后，可用 python tests/local_embeddings.py 检查最新情报、真实 CPU 推理、浏览器操作和重启。每轮公开数据可变。固定问法已用于开发评估，要验证泛化需另用新样本。

## 个人风格偏好

迁移 009 保留旧参考，首次修改时补初版。原始资料只用于本地计算。检查 style_api.py、writing/preferences.py、static/preferences.js。执行 python tests/browser_preferences.py 可隔离验证偏好试排、平台切换、图片取色和两个维度的版本恢复。个人资料与出稿快照都不能上传。

## 首要风险

本地专题有限。相同角度的手动稿件可能重复，规则会标注历史相似度，仍应逐篇人工复核。研究只保留短摘要，不能从同源链接推断独立证实。外部授权和网络范围见 TEST_REPORT.md。真实 API 联调需要单独许可，保留手工入口。

### 采集记录与追查

迁移 010 会补建历史批次摘要，核对原有 source_checks 的 batch 数。页面勾选「原有订阅」可以查看最初 13 项。先看主地址与实际下载主机，再看失败分组和限流时间。tests/browser.py 将每次采集的独立诊断另存到本机 test-results/collection-*.json，便于定位偶发变动。不要提交这个目录。

### 复查论文与机构消息

用 `.venv/bin/python tests/publications.py` 在临时库独立复查，按登记的每个栏目抽核一条。注意 ACL 年卷要按正式会议信息滚动添加。Cloudflare 5 个栏目共用一个发布主体。Smol.AI 归入间接线索。论文的卷库收录时间不代表发表时间，研究界面要写明同源。对 catalog.PAPER_WINDOWS 中的大型卷只处理前 192 KiB 的完整记录。需要全年覆盖时另行设计增量策略。2026 卷号不可硬套下一年。PULSE_DATA 路径外的源代码和实际库分开备份。

### 对照软件版本

执行 `.venv/bin/python tests/versions_live.py`，每个登记项目优先取一条非预发布记录。需联网，数据来自另一套临时库。若标为版本不同，先查看上游与下游各自发布时间。下游采用上一版不意味着上游发布有误。维护 distribution_evidence.py 时一起核对清单的包名、项目地址与版本变量，不运行任何安装脚本。

### 目录线索

catalog 中 ARTICLE_HOSTS 存放经核查的文章域名，SIBLING_FEEDS 是同机构材料清单。维护时只收录该机构自己的项目。即使公司名一致也不要自动推断两个来源互相印证。tests/test_attribution.py 覆盖跨域链接、目录变化及同名自定义源。

原项目双语更新使用 catalog.BULLETINS 的登记信息，在 editions.py 匹配同一修订。新项目要核对仓库、分支、文件名、日期写法和中英文一致性。运行 tests/publications.py 会实际重读每个栏目一项及至多三个双语待核条目。请勿把资料标注日期改成发布时间。

### 实际时钟回归

`python tests/browser_schedule.py` 在临时目录关闭订阅，从网页改备份和整理时间，等真实时钟，验证浏览器自动刷新、单个 ZIP 和重启不重复。约一到两分钟。离线 tests/test_scheduler.py 使用受控时钟测试错过的时段。恢复后在自动化任务里看原定时间和实际执行记录。切勿为测试更改系统时间或常驻库的设置。

新增专题同时维护 writing/lessons、artwork/icons、retrieval_terms 以及 tests/local_embeddings 的分组检索问题。用 verify_writing.py --replay 8 先做临时库实采，再用模拟日期检查专题去重。不足时允许减少产量。

本机质量复测用 `python tests/local_inference.py --url http://127.0.0.1:11434/v1 --model 实际型号 --exercise`。需已有可信的免费本机服务。此脚本先测试目录和两次短回复，再执行两道写作题与四道审核定位题。只通过浏览器断言不代表六题全对。查看 exercise TEXT 和 REVIEW 的逐题输出。另加 --author 会执行真实采集和双平台写作。

切入点通过 angles.py 与 scoring.score 共用一个事务，操作前检查队列、来源指纹和已有稿件。看 tests/test_angles.py 验证冲突、回滚和旧笔记更新。用 `python tests/browser_angles.py` 在空库联网，要求至少一条未写过且有两个不同原文角度的消息。它会重新分析、关闭页面、重启，再生成两平台稿件。

跨项目对照先跑 `python -m unittest discover -s tests -p test_model_mentions.py`。再在空库用 `.venv/bin/python tests/model_mentions_live.py` 回读公开发布记录，`python tests/browser_mentions.py` 验证雷达、桌面和手机对读、首稿与导出。样本变动时按记录 ID 无序对和型号 key 去重，勿将反向匹配重复统计，也不要据此增加独立报道或热度。

复测原有来源用 `.venv/bin/python verify_sources.py --initial --repeat 2 --markdown test-results/initial-report.md` 和 `python tests/browser_sources.py`。`--initial` 只有全体主地址合格才返回 0。不要用这份局部报告覆盖 SOURCE_REPORT.md。恢复标记需要最近两次检测，故正常首次连接只会显示主地址有数据。测试模拟的 13 源成功解析与实际联网状态分开记录。

### 发布说明转述与设置页

`writing/changes.py` 的每条规则绑定项目、科普角度、原文边界和两个中文版本。用 `tests/test_changes.py` 覆盖否定、版本、日期、证据变动和旧稿。联网入口见 WRITING.md。新增句式先找可访问的一手材料，只保留必要片段，补否定样例。不要把同源核对计入交叉验证。

`python tests/browser_preferences.py` 延迟设置回包和上传响应，确认未提交的文字和文件留在当前页面且平台、标题类型能落库。改动页面重绘时保留当前导入控件及焦点，无需将参考内容写入浏览器存储。

### 公开计数

从 011 升级到 012 前先备份。旧库不会从最新值推算早期读数。`tests/test_activity.py` 使用合成数据，重点检查别名、异时撤回、同秒采样、缓存、窗口、讨论串及事务回滚。运行 `python tests/browser_activity.py` 在隔离库做三轮真实 GitHub 读取，检查浏览器筛选、分页与下钻。受限网络下 Hacker News 的真实计数未联调。

### 新项目核对

运行 `.venv/bin/python tests/industry_live.py` 两轮读取 15 个项目和 10 个双语公告渠道，并为每个订阅回查一条。新增公告时在 catalog.BULLETINS 登记仓库和路径，URL 规范化根据登记清单保留行号，其他页面锚点不得用来制造不同记录。新增版本关联时先写否定、计划、错版、同名其他机构的测试。用 `tests/test_editions.py` 核对雷达中主来源、中文链接和英文链接是否各自可追溯。

## 创作规则 0.3.5

新增六个技术问题。用 `tests/changes_live.py` 验证登记项目的版本、摘要与发布原句，再运行 `verify_writing.py --replay 10` 检查候选和跨日去重。公告正文只在内存核对，普通版本介绍和原文转述走不同路径。图形测试覆盖每个专题两平台的所有标题。手动换行优先，封面标题必要时可略缩字号，正文不使用封面调整策略。
