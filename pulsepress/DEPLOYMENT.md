# 部署与运维

## 本机与服务器

首次 Windows 使用参见 [第一次使用指南](第一次使用指南.md)。Linux 使用 Python 3.12、含 FTS5 trigram 的 SQLite、Noto Sans CJK 字体。默认仅监听本机 8765，支持服务端环境变量 PULSE_PORT。若应用找不到中文字体，设 PULSE_FONT 为受信任的中文字体文件绝对路径。

配置时在本目录将 `.env.example` **复制**为 `.env`，仅在本机填写。不要覆盖已有文件。生产环境建议用受管理的服务端变量。单进程单实例，一个数据目录只能启动一个工作进程，不要使用多 worker。设置 PULSE_PASSWORD 会启用 admin 的 HTTP Basic 认证并监听全部地址，部署前配置防火墙。可选 PULSE_VIEWER_PASSWORD 为只读用户 viewer 设置独立密码。禁止明文公网暴露，VPS 仅经 HTTPS 反向代理转发，保留 Host 和 Origin，启用身份验证、请求大小限制和登录限速。

## Docker Compose

Docker Engine + Compose 2.24 以上。进入 pulsepress，先配置非空 PULSE_PASSWORD，再运行

```sh
docker compose config -q
docker compose up -d --build
docker compose ps
docker compose logs --tail=60 pulsepress
```

使用 admin 和所设密码。映射仅在主机回环 8765，容器内以普通用户运行，命名卷 pulse-data 保存到 /var/lib/pulsepress。桌面目录和命名卷互不共享。更新前从「自动化任务」备份，使用 `docker compose cp pulsepress:/var/lib/pulsepress/backups /absolute/path/private-backups` 复制到仓库**以外**的私有位置（请把最后的路径换成实际绝对路径）。停止使用 `docker compose stop`，保留卷。

云端若使用受信任的代理 CA，可以用 BuildKit 的可选密钥挂载，不能关闭 TLS 校验。

```sh
docker build --secret id=proxy_ca,src=/etc/ssl/certs/ca-certificates.crt -t pulsepress:local .
```

代理环境中容器运行时也需要受信任的证书链和代理设置。可只读挂载系统 CA bundle 到 /run/ca.pem 并设 SSL_CERT_FILE=/run/ca.pem。默认容器未包含云端私有 CA。

## 备份、导出与恢复

```sh
.venv/bin/python backup.py save
.venv/bin/python backup.py export
.venv/bin/python backup.py restore /absolute/path/backup.zip /absolute/path/new-private-data
```

Windows 用 `.venv\Scripts\python.exe`。save 在线备份 SQLite 并校验，包含本地 PNG 参考、背景和数据库内的配图参数。export 写出含私稿的 JSON，供分析，不能替代 ZIP。只恢复自己可信的 ZIP，目标目录必须不存在。停止服务，设 PULSE_DATA 为恢复目录的绝对路径，再启动核对文章和图片。旧目录不删除。备份不含 .env，定期将备份移出主机，并按自己的保留规则管理磁盘。PostgreSQL 需自行安装适配驱动、设置 PULSE_DATABASE_URL 并另配备份，目前只验证 SQLite。

## 可选外部能力

- 微信使用 WECHAT_APPID 和 WECHAT_SECRET。需要素材管理、上传图文图片和草稿权限，以及公众号侧 IP 白名单。只实现草稿，提交后状态未知时请去官方后台核实。为防重复，存在同篇提交记录时拒绝重发。小红书无自动发布。
- TEXT、REVIEW、EMBED、IMAGE 各自配置 BASE_URL、MODEL、API_KEY，变量名带角色前缀，例如 TEXT_BASE_URL。填写完整的 OpenAI 兼容基础地址，不含具体方法。OpenAI 可用 https://api.openai.com/v1，DeepSeek 文本可用 https://api.deepseek.com/v1，Gemini 的兼容入口可用 https://generativelanguage.googleapis.com/v1beta/openai。按供应商现行文档核对可用模型与参数。图片端点需要支持 b64_json。密钥不会发给浏览器。
- 默认不调用付费服务。要使用模型，必须明确设置 PULSE_ENABLE_PAID=1、每个角色的正单价（取保守上限）、网页的正 Token 与美元预算。每日按北京时间重置。费用按配置估算，失败保留预占。它不保证与供应商账单一致，请同时设置供应商侧硬额度。启用后正文及证据可能发送到选定供应商，语义搜索首次最多处理近期 50 篇；确认资料可外发后再开启。
- 可选 Brave Search 需上面同一启用开关、SEARCH_API_KEY、正的 SEARCH_DAILY_LIMIT，并显式启用订阅。按搜索次数单独限额，搜索费用未计入模型预算。需允许 api.search.brave.com，关键词将外发。
- 限制网络环境需允许订阅的实际域名、api.github.com、github.com、pypi.org，以及所用模型或平台的官方域名。HTTP 403 和未授权应保留失败状态，禁止绕过。
