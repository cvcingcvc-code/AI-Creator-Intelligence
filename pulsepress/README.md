# PulsePress · 北辰智能内容引擎

小北的AI实验室的中文内容工作台。仅服务微信公众号和小红书。所有代码、运行数据和设置独立于仓库根项目。

在 `codex/pulsepress` 分支下进入本目录。Windows 安装 Python 3.12 后双击 `start.bat`。Linux 安装 Python 3.12 与 Noto Sans CJK 中文字体，执行

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

访问本机 8765 端口，点击「执行今日工作流」。需要可访问的公开信息源。付费模型默认关闭。生成的是待人工复核的草稿，规则检查和同源版本匹配不等于独立事实核验。数据仅保存在本机 `data/`。不读取其他应用的配置或登录状态。

网页使用同源静态 JS、CSS 和 SVG，省去 Windows 上安装 Node 和启动第二个服务。后端采用 FastAPI、SQLAlchemy、SQLite、Alembic、APScheduler、Pillow。

## V0.2 情报增强

打开「全球热点雷达」可按来源、类别、日期、互动证据检索历史事件。「信息源管理」支持逐个复测、查看最近 12 次连接记录和相关间接线索。主站失败、官方备用、第三方目录分开显示。公众号和小红书始终保留人工审核。

打开「采集记录」查看某个批次，按主机、错误和状态变化排查。全量采集的对照基准不会被单源复测替换。更改网络设置后，可先复测原有订阅，或仅对近期临时失败的公开来源补采。

用 `.venv/bin/python verify_sources.py --repeat 2` 从独立空库重测所有启用的内置信息源。追加 `--markdown test-results/probe.md` 可写本地报告，请先创建 test-results 目录。该命令不读取日常稿件，不调用付费接口。历史实测见 [逐个来源的结果与样本](SOURCE_REPORT.md)。

论文可按作者、DOI 编号或链接检索。「论文选读」是限量样本，每个大型目录最多 12 条。「研究原文」会在支持的论文卷中对照编号、题名、署名和 DOI。vLLM 技术博客和 Cloudflare 的 AI 栏目核对实际源文件，日报只核对目录线索。运行 `.venv/bin/python tests/publications.py` 可在单独的空库对每个栏目抽查一条。

### 从情报到双平台文稿

在选题详情中查看「选题依据」。写作优先寻找原始题名或摘要中能定位的词，再引出适合普通读者的生活场景。24 个技术专题供本地创作，不依赖模型。另有两个资料核对专题，仅供手动使用。素材有限时自动减少数量。查看[本地写作与样本检验](WRITING.md)。

## V0.3 创作增强

打开「待审核草稿 → 写作依据」对照出处，检查首稿采用的是本地内容还是模型建议。「模型与系统设置」可以指定写稿方式。使用本机或外部兼容接口前请读[模型连接指南](MODEL_GUIDE.md)。每个版本都需要人工核对。

在「图文素材」点击图片名称，预览主题或图形，选择是否整篇换色。程序化排版可离线生成两平台封面、知识卡和原理图。打开「版本历史」比较修改，按需恢复文字、配图或完整图文。所有恢复都形成新的待审版本。

在「模型与系统设置 → 个人风格库」导入自己的作品，分别给公众号和小红书设置题型、段落和主题色。可用本机示例试排，停用参考、编辑原文或恢复历史偏好。详见[个人参考的使用](WRITING.md#个人参考的使用)。

「历史内容库」可以查全库标题、正文、摘要、标签和知识点，支持按平台、发布状态与创建日期组合筛选。可选安装[本机中文向量检索](optional/README.md)，先预览要发送的文字，再按批建立索引。没有模型时仍可全文搜索。

## 日常与开发

- [第一次使用指南](第一次使用指南.md) · [模型连接指南](MODEL_GUIDE.md) · [部署与备份](DEPLOYMENT.md) · [测试报告](TEST_REPORT.md)
- [项目进度](PROJECT_STATUS.md) · [版本记录](CHANGELOG.md) · [路线图](ROADMAP.md) · [任务清单](TASKS.md)
- [架构](ARCHITECTURE.md) · [数据](DATABASE.md) · [HTTP API](API.md) · [开发交接](HANDOFF.md)

编辑时使用「选段改写」对照并手动采用建议。手机预览支持未保存的内容。复制公众号排版会携带内嵌原理图，平台粘贴时可能过滤图片，请核对或从 ZIP 手动补图。

运行离线回归用 `.venv/bin/python -m unittest discover -s tests -v`。浏览器回归需另备 Playwright、Chromium 与 Pillow，执行 `python tests/browser.py`。只测试编辑器时可以执行 `python tests/browser_offline.py`，使用明确标记的隔离样本。测试会联网读取公开来源，用独立临时数据库；不会执行真实平台写入。
