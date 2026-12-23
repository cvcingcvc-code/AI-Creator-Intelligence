"""Separately maintained technical explainers scoped to observed phrases."""
import json
import re
from urllib.parse import quote
from collector import get_bytes

CONCEPTS=[
 (r"\bmcp\b","AI 怎么知道自己能用哪些工具？","MCP 工具发现","连接服务|读取工具说明|请求执行",
  "客户端与工具服务建立连接后，可以查询可用工具的名字、用途和参数结构。模型能据此提出调用请求，真正决定是否执行、可以读写哪些数据的是宿主和服务端。协议统一了描述方式，权限边界还得单独设计。",
  "给测试助手接一个只读库存查询工具。输入款号后，先检查它选择了哪个工具，再用一个不存在的款号看看它会不会编出库存。",
  "会列出工具不代表获得了访问所有数据的授权","工具名、参数范围和拒绝记录"),
 (r"reasoning effort|thinking budget","AI 的思考档位调高就一定更好吗？","推理预算","定义任务|分配推理预算|比较输出",
  "一些模型允许调整回答前用于推理的计算量。配置更高的推理强度可能增加延迟和词元用量，具体分配由模型和服务端决定。不能把档位当作对准确率的承诺。",
  "把一张含有跨月退款的模拟账单交给助手，保持问题不变，仅切换推理档位，对照手算的净额。",
  "在简单任务上花更多时间可能没有相应收益","正确率、等待时间和实际费用"),
 (r"asr\b|transcription|speech","语音识别为什么听错专有名词？","语音识别","切分声音信号|提取语音特征|解码为文字",
  "语音识别系统从音频提取特征，根据这些线索和前后文预测文字。发音相近的词会竞争，同一段声音也可能有多个解释。噪声、口音和领域词汇都可能改变识别结果。",
  "用虚构的产品名录一段介绍，分别在安静和有背景音乐的情况下转写，标出产品名和数字出错的位置。",
  "文字读起来流畅时仍可能出现数字和名称错误","专有名词、数量与时间点"),
 (r"quantiz|\bint4\b|\bfp8\b","模型瘦身之后，答案会变吗？","模型量化","选择计算精度|映射数值|复查效果",
  "量化会用更少的比特表示一部分数值。有限的表示范围导致不同原值可能映射到同一个近似值。它能节省存储，实际运行速度还要看硬件有没有相应支持。",
  "准备几张价格相近的模拟报价单，让同一模型的两个精度版本分别提取小数点后的金额，用原表核对。",
  "模型文件变小不保证每种设备上都更快","金额误差、峰值内存和首字延迟"),
 (r"security|permissions?\b|sandbox","给助手开权限之前，先问哪三个问题？","最小权限","列出工作范围|只开放必要操作|核对变更",
  "模型给出的动作需要由运行程序执行。程序能接触的文件和服务越多，错误操作影响的范围也可能越大。把读取、写入和发送分成独立权限，才能让授权与任务匹配。",
  "先准备一个只有公开资料的演示文件夹，要求助手只读整理目录，核对它提出的每一项写入操作是否真的必要。",
  "一次同意可能覆盖之后多次操作，授权范围需要逐项看清","可读范围、写入目标和外发权限"),
]


def lesson(source,summary,defaults,fallback):
    for pattern,*entry in CONCEPTS:
        if re.search(pattern,summary,re.I):
            return entry
    return defaults.get(source,fallback)


def registry(source,title):
    packages={"OpenAI Python":"openai","vLLM":"vllm","Transformers":"transformers"}
    if source not in packages or " 发布 " not in title:
        return None
    version=title.split(" 发布 ")[-1].lstrip("v")
    if not re.fullmatch(r"[\d.a-zA-Z_-]{1,40}",version):
        return None
    name=packages[source]
    try:
        response=json.loads(get_bytes(f"https://pypi.org/pypi/{name}/{quote(version)}/json"))
        if response["info"]["version"]!=version or not response["urls"]:
            return None
        return dict(name="PyPI · "+name,url=f"https://pypi.org/project/{name}/{version}/",
                    published=response["urls"][0]["upload_time_iso_8601"],
                    excerpt=f"可核对 {name} {version} 的发行文件和时间，不能证明性能或宣传语。",
                    status="包仓库与项目版本号匹配，可能为同一维护者")
    except Exception:
        return None
