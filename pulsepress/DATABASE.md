# 数据与恢复

默认数据在本目录的 data/pulse.db，SQLite WAL、外键约束、20 秒写等待。日期为含 +08:00 的 ISO 字符串。d.init() 运行 Alembic 版本 001、002，随后补齐预置订阅与行业。表名见 db.py，所有业务表都有整数 id 和创建时间 created。

| 表 | 用途与关系 |
|---|---|
| sources、keywords、industries | 来源及最近检查、关键词类别与行业词典 |
| raw_items、events、event_sources | 原始信息的规范 URL、标题键、内容指纹、来源与事件；独立来源可关联同一事件。events.parent 指向较早的同项目版本。 |
| topics、topic_scores | 每个事件一个选题，分项与总分变化追加历史 |
| research_notes、knowledge_cards | 证据链接、短摘录、核对状态、技术解释与案例 |
| articles、article_versions、drafts | 每个选题各平台至多一稿。rev 提供编辑冲突检测。版本快照存文案，图片不随旧版恢复。 |
| visual_assets、backgrounds | 卡片位置、模板、文字与颜色，可选插画文件名 |
| distribution_jobs、publish_records | 按稿件、版本、通道记录。发布链接唯一，微信远程返回标识与手动发布分开。 |
| performance、feedback、reviews_daily | 追加真实累计值、人工评分、拒绝原因和复盘；统计使用最新一次回填 |
| style_profiles、article_vectors | 私人参考、句式与配色统计、按文章版本和模型缓存向量 |
| agent_runs、model_usage | 任务参数、槽、阶段、重试与日志；模型预算与估计费用 |
| settings、setting_history | 当前配置、搜索配额和旧版本，可在界面回滚 |
| library | SQLite FTS5 trigram 虚拟表，文章增删改触发器维护；短查询走子串匹配 |

业务关系以 SQL 外键和唯一约束声明。默认只留来源短摘要，不缓存全文。数据库、备份、导出、参考图、密钥、测试产物均不入库。详见 [备份与恢复](DEPLOYMENT.md)。不要把正在写入的 SQLite 主文件单独当成完整备份。
