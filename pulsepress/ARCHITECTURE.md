# PulsePress 架构

## 取舍

面向单人桌面与小型 VPS。FastAPI 同时托管静态前端和 API，浏览器使用原生 JavaScript、CSS 和标准 DOM。图表由 CSS 和 SVG 绘制。省去单独的 Next.js、TypeScript、Tailwind、shadcn、Node 构建与跨域端口，确保 Windows 只装 Python 也能启动。代价是前端没有类型检查，需持续做浏览器回归。后端使用 Pydantic、SQLAlchemy Core、Alembic、APScheduler。队列落 SQLite，单实例文件锁和串行消费者适用于个人工作量。无 Redis、用户系统或分布式锁依赖。

## 角色与依赖

| 职责 | 入口 | 持久化结果 |
|---|---|---|
| Collector | collector.collect | 信息源状态、原始短摘要、URL 与指纹 |
| Analyst | collector.classify、editorial.analyze | 行业、聚合事件、同项目关联、证据和编辑推断 |
| Researcher | editorial.research、insights.registry | 发布页对照、可用的 PyPI 版本证据与待查问题 |
| Topic Editor | editorial.analyze、ranked | 八项评分和理由、候选名单 |
| WeChat Writer | editorial.compose、insights.tutorial | 中文长文和五个备选标题 |
| XHS Writer | editorial.compose | 独立短笔记、标签、首评 |
| Visual Designer | visuals、models.background | 可编辑布局，按需生成 PNG 与 SVG |
| Reviewer | editorial.review | 独立规则与可选模型反馈，不自动确认事实 |
| Distributor | main.decide、exports、wechat | 下载包、手动准备、微信草稿请求和发布记录 |
| Optimizer | optimizer.report、editorial.analyze | 真实数据复盘与有限的人工评分反馈 |

## 流程与边界

1. 首次运行 Alembic 升级并幂等注册订阅和行业。jobs.tick 按 Asia/Shanghai 匹配分钟，任务槽唯一。半自动每两小时采集分析，06:30 分析、07:00 研究、07:30 写作、08:00 配图审核、08:30 汇总、21:00 复盘。持续模式把周期采集扩展到完整工作流。配置持久化，服务离线期间漏跑的时间槽请手动补跑。
2. 每个工作流按阶段提交检查点，异常最多两次自动重试，网络有连接及读取超时。五路并行采集，单个生产任务串行。停止与五分钟阶段时限在阶段边界和批处理成员之间生效，不能硬中断正在执行的库调用。单源失败显示在雷达，全部不可用时采集任务失败。
3. 默认权重 15/15/15/15/15/10/10/5。时效按发布时间 15 天内线性衰减，关注度按版本 reactions 或 HN 积分对数折算，缺失为零并显示数据不足。知识增量以摘要长度作粗略代理，实用和视觉分取决于案例与可画步骤；它们是编辑规则。至少 3 条同源人工评分才会影响定位匹配分。自动候选要求近 45 日、摘要不少于 100 字符、非已识别预览版本、达到最低分。自动创作按已有选题与概念去重，手动可跟进不同版本。
4. 没有足够样本时不输出舆情百分比。规则和短摘要不能代替独立调查。模型只在有明确付费开关、角色配置、预算和价格上限时启用，失败不自动再次调用该请求。写作和审核分角色，不将外部资料当成工具指令。
5. 分发不属于调度计划。文章核验、确认、分发准备、回填链接是独立动作。正式发布必须在官方平台手动完成。微信公众号只调用草稿相关接口。

## 后续扩展

先做真实授权联调与来源可靠性观察，再按实际积累评估异步进程、全文分词或向量数据库。PostgreSQL 的锁、全文搜索、迁移和备份需要专项验证。新增列必须写新 Alembic 迁移，不要依赖启动时自动改表。
