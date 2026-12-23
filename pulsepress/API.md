# HTTP API

所有请求与页面同源。开启认证后使用 HTTPS + HTTP Basic，admin 可写，viewer 只读。非 GET、HEAD 操作要求 X-Pulse 请求头值为 1。JSON 请求使用 application/json。不要在请求体中传模型或平台密钥。Pydantic 字段可在本机 /openapi.json 查询。

| 方法与路径 | 输入或用途 |
|---|---|
| GET /api/state | 最近事件、稿件、队列、配置和用量，不含凭证。工作台窗口为最近 600 条情报、300 篇文章、50 次执行。 |
| GET /api/topic/{tid} | 事件、八维分、知识卡、证据和笔记 |
| POST /api/run | kind 为今日工作流、全网检索、分析、研究、创作、配图、批量审核、整理、复盘、备份、指定研究或指定创作。指定任务传 topic，创作再传 platform 为微信或小红书。返回任务 id。 |
| POST /api/cancel/{jid} | 在下一检查点取消 |
| GET、POST /api/article/{aid} | 读取稿件、图片、版本、HTML；修改需 rev、title、body、tags、comment |
| POST /api/decision/{aid} | rev、action、可选 text。操作为审核、核验、通过、退回、准备、已发布。退回要原因，已发布要真实平台链接。 |
| GET /api/export/{aid}/{fmt} | html 或 zip，取已保存版本 |
| GET /api/image/{vid}.{fmt} | png 或 svg，按需渲染 |
| POST /api/image/{vid}、/api/order/{aid} | 单张 heading、content、accent、template；排序提交同稿全部图片 id 数组 |
| POST /api/background/{vid}、/api/rewrite | 可选插画、选段改写。后者传 body |
| GET /api/search?q=...、POST /api/semantic | 全文搜索或语义检索，后者传 q |
| POST /api/config | 提交 /api/state 的完整 config 对象，评分项合计必须为 100 |
| POST /api/source/{sid}、/api/entry | 启停来源；新增 kind、word、value，重复关键词会移除 |
| POST /api/style、/api/style/image | name 与 content，或直接上传 PNG、JPEG 二进制 |
| POST /api/wechat/check | 使用服务端凭证检查草稿读取权限 |
| POST /api/wechat/draft/{aid} | 仅人工确认后调用。rev 和明确的 confirm 字段，上传素材并创建草稿，无公开发布方法 |
| POST /api/performance/{aid} | 仅对已回填作品提交真实指标键值，人工评分范围 0 至 5 |

非成功状态包括 400 业务条件、401 身份、403 访问保护、404 记录不存在、409 版本冲突、422 格式错误。队列返回成功只表示已入队。最终状态和失败原因看 agent_runs。接口不支持代用户公开发布。
