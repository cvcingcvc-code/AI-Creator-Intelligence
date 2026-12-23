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
