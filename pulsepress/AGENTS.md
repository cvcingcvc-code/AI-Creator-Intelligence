# PulsePress 开发约束

- 只在 codex/pulsepress 分支的 pulsepress/ 工作。既有仓库项目与 main 不作修改，不合并。
- 保持中文界面与离线创作能力。两个平台都必须经过人工确认。禁止实现自动公开发布、抓取 Cookie 或绕过平台授权。
- 证据、推断、测试样本、真实结果分开标注。缺少事实或互动时保留未知。禁止上传数据库、私稿、密钥和私人参考素材。
- Python 3.12。启动和测试均从本目录运行。联网回归用 python tests/browser.py，需要 Playwright、Pillow、Chromium 与服务端 .venv。测试使用独立目录。
- 提交前运行回归、检查 git diff 与跟踪文件列表。阶段提交仅同步到 codex/pulsepress，更新交接记录。
