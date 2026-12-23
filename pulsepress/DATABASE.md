# 数据与恢复

默认数据在本目录的 data/pulse.db，SQLite WAL、外键约束、20 秒写等待。系统时间为含 +08:00 的 ISO 字符串。原文仅提供日期时保留 YYYY-MM-DD。无可靠发布时间时 published 为空，收录日期及更新时间使用独立的时间标签。d.init() 运行 Alembic 版本 001 至 004，随后幂等补齐预置订阅、行业词典和旧记录指纹。表名见 db.py，所有业务表都有整数 id 和创建时间 created。

| 表 | 用途与关系 |
|---|---|
| sources、keywords、industries | 来源及最近检查、关键词类别与行业词典 |
| raw_items、events、event_sources | 原始信息的规范 URL、标题键、内容指纹、来源与事件；独立来源可关联同一事件。events.parent 指向较早的同项目版本。 |
| source_checks | 每个批次每个订阅的状态、原因、请求主机、耗时、解析条数、合格条数、去重计数、重试时间及公开元数据。304 沿用上轮合格数，当轮新增与重复为零。 |
| item_observations | 每个订阅与规范 URL 一条来源记录，关联 raw_items。保留中英文版本、入口、短摘录、引用、主体、归并依据及最后观测时间。 |
| item_features | 每个 raw_items 记录一组可复用特征。版本或论文标识、标题与内容指纹、实体、动作和数值用于跨批次匹配。 |
| topics、topic_scores | 每个事件一个选题，分项与总分变化追加历史 |
| research_notes、knowledge_cards | 证据链接、短摘录、核对状态、技术解释与案例 |
| articles、article_versions、drafts | 每个选题各平台至多一稿。rev 提供编辑冲突检测。版本快照存文案，图片不随旧版恢复。 |
| visual_assets、backgrounds | 卡片位置、模板、文字与颜色，可选插画文件名 |
| distribution_jobs、publish_records | 按稿件、版本、通道记录。发布链接唯一，微信远程返回标识与手动发布分开。 |
| performance、feedback、reviews_daily | 追加真实累计值、人工评分、拒绝原因和复盘；统计使用最新一次回填 |
| style_profiles、article_vectors | 私人参考、句式与配色统计、按文章版本和模型缓存向量 |
| agent_runs、model_usage | 任务参数、槽、阶段、重试与日志；模型预算与估计费用 |
| model_checks | 目录检查的端点签名、允许的匹配项、状态码和脱敏原因。没有请求正文。 |
| model_calls | 按端点和 model_usage 记录预占、实际返回用量、成功或失败、耗时、脱敏原因。 |
| settings、setting_history | 当前配置、搜索配额和旧版本，可在界面回滚 |
| library | SQLite FTS5 trigram 虚拟表，文章增删改触发器维护；短查询走子串匹配 |

业务关系以 SQL 外键和唯一约束声明。默认只留来源短摘要，不缓存全文。数据库、备份、导出、参考图、密钥、测试产物均不入库。详见 [备份与恢复](DEPLOYMENT.md)。不要把正在写入的 SQLite 主文件单独当成完整备份。

## 从 V0.1 升级

先用旧版的备份入口创建快照并关闭旧进程。新版启动自动补齐 003 的三张表及旧记录特征、004 的两张模型检查与调用表。升级保留原稿、草稿版本、已有订阅开关和自定义词典。旧版没有逐源请求历史，因此最近状态以升级后首次实测为准。要回到旧版本，请用旧代码和升级前快照恢复到新目录。

迁移 005 增加 model_requests、article_origins、review_runs。第一张表保存自动任务请求键与预占用量记录的唯一关系。第二张表按稿件版本保留写作方法、素材快照、规则版本和结果。第三张表保留分版审核、检查项及对应调用记录。历史稿件不倒填缺失的生成方式，未被采用的模型正文不写入数据库。备份需保护来源摘录与私人草稿。
