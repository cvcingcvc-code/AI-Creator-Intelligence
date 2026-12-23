# HTTP API

所有请求与页面同源。开启认证后使用 HTTPS + HTTP Basic，admin 可写，viewer 只读。非 GET、HEAD 操作要求 X-Pulse 请求头值为 1。JSON 请求使用 application/json。不要在请求体中传模型或平台密钥。Pydantic 字段可在本机 /openapi.json 查询。

| 方法与路径 | 输入或用途 |
|---|---|
| GET /api/state | 最近事件、稿件、队列、配置和用量，不含凭证。工作台窗口为最近 600 条情报、300 篇文章、50 次执行。 |
| GET /api/models | 四个角色的状态、允许型号、目录结果、最近调用、当天用量。不会主动探测 |
| POST /api/models/{role}/probe | slot、model，仅读取所选目录，不请求生成，返回匹配项和脱敏状态 |
| POST /api/models/{role}/select | slot 取 primary、alternate 或 disabled，前两项需传允许的 model |
| POST /api/models/{role}/trial | 仅本机 TEXT 或 REVIEW，固定测试问题，最多 180 输出 Token |
| POST /api/models/{role}/exercise | 仅当前本机型号。slot、model 和从 0 开始的 index。TEXT 两题、REVIEW 四题，每次只运行一题，返回预期、观察结果、是否匹配和用量。不能自定义输入 |
| GET /api/topic/{tid} | 事件、八维分、知识卡、历史进展 parent、可对照的历史稿件 related、选题依据 event.analysis.selection、逐条出处 citations（如有则含 byline、doi 与抽样范围 scope）和研究笔记。angles 提供原文中的选项、历史用稿、锁定状态和 revision。note_stale 表示既有笔记的首条材料已有变化 |
| POST /api/topic/{tid}/angle | 提交当前 angles.revision 与 options 中的 key，空字符串恢复自动。角度、知识卡和评分在同一事务更新。已有稿件、队列繁忙或页面过期返回 409，不请求模型 |
| GET /api/radar | 全库分页检索，支持 q、industry、category、source、days、evidence、angle、order、page。angle 可筛多个角度、已手选、需重选，三者均限未创作的选题。每页 20 个事件，按资料时间、入库或评分排序。q 可查标题、摘要、byline 署名、DOI 和完整 DOI 链接。 |
| GET /api/source/{sid}/checks | 最近 12 次诊断、主地址错误、请求路径、公开样本和限流时间 |
| GET /api/source/{sid}/leads | 最多 10 条二次目录中标记的相关线索，原文可用性另行确认 |
| POST /api/source/{sid}/check | 复测一个已启用的公开来源并更新分析，遵守上游限流，拒绝付费搜索 |
| GET /api/collections | page 从 1 开始，每页 12 批。scope 为全部、全量采集、单源复测、原有订阅复测或临时失败补采。initial 和 temporary 是当前可选来源数。 |
| GET /api/collections/{identifier} | 当前记录、上次全量对照、逐源状态、归因和重试轨迹。地址只返回主机名。历史多源记录可作对照，未参与本批的来源另列。 |
| POST /api/run | kind 为今日工作流、全网检索、原有订阅复测、临时失败补采、分析、研究、创作、配图、批量审核、整理、复盘、备份、指定研究或指定创作。指定任务传 topic，创作再传 platform 为微信或小红书。返回任务 id。 |
| POST /api/cancel/{jid} | 在下一检查点取消 |
| GET、POST /api/article/{aid} | 读取稿件、图片、版本、HTML；修改需 rev、title、body、tags、comment |
| POST /api/decision/{aid} | rev、action、可选 text。操作为审核、核验、通过、退回、准备、已发布。退回要原因，已发布要真实平台链接。 |
| GET /api/export/{aid}/{fmt} | html 或 zip，取已保存版本 |
| GET /api/image/{vid}.{fmt} | png 或 svg，按需渲染 |
| GET /api/image/{vid} | 图片参数及当前稿件版本，不返回本机文件名 |
| POST /api/image/{vid}/preview、/api/image/{vid} | 均需 rev、heading、content、accent、template，可选 remove_artwork、theme、motif、sync_theme。GET /api/image/{vid} 返回可用 themes 和 motifs。预览只返回单张 PNG，不保存。保存时 sync_theme 为 true 会在同一事务内为本稿其他卡片应用主题和强调色 |
| POST /api/order/{aid} | rev 与 ids 数组，包含本篇小红书全部图片的 id |
| POST /api/article/{aid}/watermark | rev 与 watermark，本稿最多 30 字，空串移除 |
| GET /api/article/{aid}/versions?before=... | 取早于指定版本的最多 50 条，倒序 |
| GET /api/article/{aid}/versions/{target} | 当前版本相对指定旧版的文字、图片差异及允许的恢复方式 |
| GET /api/article/{aid}/versions/{target}/image/{vid}.{fmt} | 按旧版参数生成 png 或 svg |
| POST /api/article/{aid}/restore | 当前 rev、旧版 target 与 mode，取图文、文字或配图。创建新版本并重新审核 |
| POST /api/background/{vid}?rev=...、/api/rewrite | 可选封面插画、选段改写。后者传 body 等字段，见下文 |
| GET /api/search?q=... | 兼容的稿件全文搜索，最多 100 条 |
| GET /api/library | q、platform、state、days、page。返回 matches、total、pages、page、terms。每页 20 个摘要 |
| GET /api/semantic/status | 模型、目标摘要 target、批次摘要 ticket、本批具体节选 preview、用量预估、缺口和最近任务 |
| POST /api/semantic/index | 提交 ticket 和布尔值 allow_remote，加入 1 至 12 篇可取消索引任务，返回任务编号。材料或配置变动时可能返回 409 |
| POST /api/semantic | q、platform、state、days、enrich、target、allow_remote、request_id。最多查询一次向量，显示前 10 篇。未索引等情况会返回全文搜索结果和原因 |
| POST /api/config | 提交 /api/state 的完整 config 对象，评分项合计必须为 100 |
| POST /api/source/{sid}、/api/entry | 启停来源；新增 kind、word、value，重复关键词会移除 |
| GET /api/style?page=1 | 参考名称、启用状态、平台、类型、版本、数值和色板，每页 15 条 |
| POST /api/style、/api/style/image | 前者提交 name、content，可选 platform、kind、enabled。后者直接上传 PNG 或 JPEG，可在查询参数指定 name、platform、enabled |
| POST /api/style/sample/{id}/detail | 管理员按需读取原文或缩略图及历史清单。可传查询参数 target 查看旧版 |
| POST /api/style/sample/{id}、/restore | 前者提交 rev、name、kind、platform、enabled 和文字参考的 content。后者传 rev、target，恢复为新版本 |
| POST /api/style/rules/{platform}/detail | 管理员读取当前偏好、统计和版本记录，可选查询参数 target |
| POST /api/style/rules/{platform}/preview | 传 rev 和 choices，使用本地示例试排文字和封面，不请求模型，不保存 |
| POST /api/style/rules/{platform}、/restore | 前者传 rev 和 choices，后者传 rev 和 target，可用 0 恢复默认 |
| POST /api/wechat/check | 使用服务端凭证检查草稿读取权限 |
| POST /api/wechat/draft/{aid} | 仅人工确认后调用。rev 和明确的 confirm 字段，上传素材并创建草稿，无公开发布方法 |
| POST /api/performance/{aid} | 仅对已回填作品提交真实指标键值，人工评分范围 0 至 5 |

非成功状态包括 400 业务条件、401 身份、403 访问保护、404 记录不存在、409 版本冲突、422 格式错误。队列返回成功只表示已入队。最终状态和失败原因看 agent_runs。接口不支持代用户公开发布。

风格平台使用「微信」或「小红书」，参考还可以选「通用」。文字类型为「标题」「文章」「笔记」。图片最大 6 MB、每边最多 4096 像素。choices 字段定义见 writing/preferences.py。每个平台独立维护偏好 rev。私人参考编辑和偏好保存遇到 409 时需要重读当前状态。

状态接口支持 `?compact=true`，供网页刷新概览时使用，省略原始信息列表、文章全文和详细分析。source_health 分开统计订阅、正式发布主体、目录来源和主机。intelligence 是全库行业分布与近 7 日入库趋势。

例子 `GET /api/radar?category=论文&days=30&order=评分&page=1`。检索条件「有互动」要求真实指标，「多条记录」包含同源与译文，「多方报道」只表示有多个来源主体。真实的事实确认仍由用户负责。

历史库支持平台「全部、微信、小红书」和状态「全部、未发布、待审核、已确认、待手动发布、已发布」。days 为 0 至 3650，0 表示不限，按北京时间的创建日期过滤。q 最多 200 字。外部模型需管理员明确传入 allow_remote 为 true。外部查询还需刚核对的 target 与唯一的 request_id，长度为 12 至 72 位英文字母、数字、连字符或下划线。enrich 默认开启本地知识点加分。请用 semantic 字段判断是否实际进行了向量排名，similarity 为原始余弦值，bonus 为可选加分，cue 为命中的关联词。ticket 用于检测材料变化，权限仍由服务端校验。

角色路径使用大写 TEXT、REVIEW、IMAGE、EMBED。型号、供应商和地址由服务端环境限定。选择主组、备用组或关闭角色均为持久设置。详见[模型连接指南](MODEL_GUIDE.md)。

配置中的 writing_mode 支持 自动、开头润色、全文改写、本地专题。GET /api/article/{aid} 的 generation 返回初稿的方式、依据和采用记录，note 返回对应来源快照，review 是当前版本最近审核记录。旧稿可无 generation。模型请求成功不等于候选稿被采用。

稿件详情的 facts 包含来源核对范围、items、pending 和最近 50 条 history。POST /api/article/{aid}/facts 使用 rev、key、outcome、reason、link 与 last。outcome 为已核对或存疑，reason 为 4 到 400 字，link 仅接受公开 HTTPS 或空值，last 传该项最新意见的 id，无意见时传 0。只接受待审核稿件。不请求外部链接。记录意见会撤销整篇确认。仍有待核项时，核验、确认和提交不会放行。

POST /api/article/{aid}/preview 使用与保存相同的字段，返回 html 与 saved，预览不写入数据库。稿件保存支持可选 intro，最多 400 字。导出支持可选 rev，版本不一致时返回 409。

POST /api/rewrite 接收 body、article、rev、mode 与可选 use_model、request_id。默认只用本地规则。调用模型时要求指定稿件、版本和 12 至 72 位本次请求编号。同一编号不会重复发模型请求。选段上限 2000 字。响应含建议正文、类型、差异片段、锁定提示和模型调用情况。该操作不会保存文章或核验意见。

对已适配的软件研究，note.evidence 的下游发行记录同时返回 owner、expected、version、alignment、status、checked 和 url。alignment 表示一致、版本不同或未核到。note.findings 的版本对照概述和 article.facts.source.versions 区别于独立核验。

来源的 initial 标出原有订阅，companions 为同机构有数据的已登记来源 ID。GET /api/source/{sid}/leads 按链接去重显示最近 10 条目录线索。destination 只比较目标主机，checked 和 result 取自包含该条目的最近研究记录。

GET /api/radar 可用 evidence=中英对照 或 evidence=双语待核。返回的 parallel 与 parallel_warning 含英文短标题、固定行链接、共同标记与待核说明。可检索两种语言。筛选依据为分析时选择的首条出处。

GET /api/schedule 是调度状态的只读接口，返回当前计划接下来最多八次触发 upcoming、上次检查 checked、最近的补跑或合并 recovery、最新任务号 head 和 sqlite 标记。时间为带东八区偏移的 ISO 8601。POST /api/config 增加 catch_up 布尔开关与 backup_time（HH:MM，默认为 03:15）。旧版配置缺省开启当日补跑。切换到手动或暂停时，已排队的定时任务取消，运行中的定时任务到下一个检查点停止。手动任务不受影响。

在 `GET /api/radar` 使用 `evidence=型号对读` 筛选。`model_peers` 提供候选事件号、来源记录号、主体、日期差与型号对照。研究后 `GET /api/topic/{tid}` 的 `note.evidence[0].comparisons` 与稿件详情的 `facts.source.comparisons` 分别返回最新研究和写稿当时的结果。每项包含 key、label、lead、other、matched、reason、checked。matched 仅指两边回读时都出现了该型号。未对读时可能没有此字段。没有通过该接口任意抓取链接的功能。

`GET /api/source-access` 只读取最初 13 个内置订阅的最近两条检测。items 的 latest 和 previous 区分首选结果、备用状态码和合格数量。recovered 只统计本次 HTTP 200 且有合格主地址条目、上次主地址没有合格结果的已启用订阅。未检测的订阅不计入 no_data。proxy_hosts 是最近一轮明确收到代理 403 的内置域名去重列表，可能含备用。服务端不据此变更权限。复测沿用 `POST /api/run` 的「原有订阅复测」。

GET `/api/topic/{tid}` 的可空 `change` 仅代表当前有效研究和当前角度能对上的发布原句。`key` 为规则名，`quote` 为必要原文，`checked` 为北京时间，`long`、`short` 是两种平台转述。GET `/api/article/{id}` 的 `generation.context.change` 在有可用原句时保存前三项。该稿消息句使用 `generation.context.fact`，查阅历史稿时不用当前研究覆盖。

GET `/api/activity` 可传 `kind=github|hn`、`days=1|7|30`、`direction=增加|减少|持平|单次`、`q`、`industry` 和 `page`。默认按近 7 天的 GitHub 读数查询。一次返回 8 条，`stats` 是筛选方向前各类条目数，`delta` 为所选时间内末值减首值。单一采集时刻的差值为 null。GET `/api/topic/{tid}` 的 `activity` 返回该选题最近 30 天的各条记录。

GET `/api/activity/{id}?days=7&until=…&page=1` 使用列表末次读数 ID 和条目中的 `until`（Unix 秒）锁定查询范围，时间跨度与列表一致。每页至多 24 次读数，含采集时间、可核对的分项、评论数与可选批次号。分项缺失时返回 null。查询本身不联网。

GET `/api/radar` 的中英对照筛选也覆盖同一事件中非首条的公告。若版本页为主来源，`origin`、`summary` 保持该版本的值，`notice` 提供中文公告的 title 和 url，`parallel` 或 `parallel_warning` 关联同一修订的英文标题、链接与提示。资料中的 `project_field` 表示按登记项目补充的行业，不属于原文技术关键词。
