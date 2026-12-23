# 可选的本机中文语义检索

PulsePress 的历史库自带全文搜索。希望用意思相近的句子查找稿件时，可在同一台电脑上另开本机向量服务。以下步骤使用 Python 3.12 和 CPU。主程序、默认镜像和 Windows 离线依赖包均不包含这个服务的依赖或模型。没有运行这些命令时，主程序不会下载模型。

## 一次性准备

从 pulsepress 目录运行。下面是 Windows 命令提示符命令。先确认允许从 PyPI 下载依赖、从 npm 仓库获取模型数据。已有完整的模型目录时跳过第三行。

```bat
py -3.12 -m venv .venv-bge
.venv-bge\Scripts\python -m pip install --only-binary=:all: --require-hashes -r optional\requirements.txt
.venv-bge\Scripts\python optional\fetch_model.py --dir data\models\bge
.venv-bge\Scripts\python optional\check_model.py --dir data\models\bge
```

在 Linux 上将第一行换成 `python3.12 -m venv .venv-bge`，其余命令使用 `.venv-bge/bin/python`，把路径里的反斜杠改为正斜杠。在 Linux 实测可用，Windows 尚待实机验证。

- 可选服务使用 [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) 的 [Xenova 量化 ONNX 与分词器](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)，输出 512 维。使用首个词元、L2 归一化、最长 512 个词元。
- 手动下载使用固定的 `@lemoncat7/dsh-companions-bge-small-zh@1.0.0` 数据包，校验整个包的 SHA-512，只取模型、分词器、清单和许可说明，不执行包中的脚本。包内声明模型为 MIT，词表为 Apache 2.0。请查看同目录 NOTICE 和许可文本。
- 自备文件时按上面的转换版本下载 `onnx/model_quantized.onnx`，以 `model.onnx` 保存，并放入同版 `tokenizer.json`。两者的长度与 SHA-256 必须与 bge_files.py 一致。文件校验通过表明内容与固定版本相同，仍需信任权重来源。下载器遇到已有目录直接退出。
- 检查命令只请求进程内测试客户端，覆盖向量维数、归一化、中文相似度、禁用外部来源和载荷限制。

## 每次使用

先用单独的终端启动服务。关闭该终端后全文搜索仍可使用。

```bat
.venv-bge\Scripts\python optional\embedding_server.py --dir data\models\bge
```

在 PulsePress 的本机 .env 对应项设为以下值。检查其他模型角色的配置，开启本机调用会影响其他已选中的本机模型。仅绑定本机回环地址，不能通过代理向外开放。该服务没有口令，同机进程也能调用。

```dotenv
PULSE_ENABLE_LOCAL=1
PULSE_ENABLE_PAID=0
EMBED_PROVIDER=local
EMBED_BASE_URL=http://127.0.0.1:18787/v1
EMBED_MODEL=bge-small-zh-v1.5
```

重启主程序，在「模型与系统设置」检查向量角色，设置每日 Token 上限，例如 30000。美元预算可保持零。打开「历史内容库」，展开本批文字，确认后建立索引。每批最多 12 篇。普通搜索不调用模型。「语义检索」一次只编码一个问题，用本机已有向量进行比较。点击「结合知识点关联词」可切换是否启用本地排序加分。

## 复测

已具备浏览器开发依赖时，在 pulsepress 目录运行 `python tests/local_embeddings.py`。如果服务更换了端口，可传 `--url http://127.0.0.1:18788/v1`。该回归另外从公开来源取最新资料，在临时数据库生成最多 20 份稿件，向指定的免费回环服务发送测试文字，检查组建索引、手机条件筛选、排序和重启复用。模型测试会消耗本机资源。不要把本机地址转发到计费服务。
