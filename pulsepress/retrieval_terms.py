"""Reader terms for local reranking only. These words do not establish event evidence."""

from __future__ import annotations

import re
from functools import lru_cache

import writing

# Short, everyday descriptions of teaching topics, separate from literal source anchors.
VOCABULARY = {
    "智能体调用链": "调用轨迹 步骤日志 操作记录 请求标识 业务回执 trace span",
    "智能体预算": "花销 智能体费用 预留 账单 额度 用量超支",
    "模型路由": "模型切换 分流 路径选择 路由 匹配模型",
    "模型自检": "自查 幻觉 纠错 事实核对 信息缺失",
    "知识图谱": "图谱 人物关系 有向边 实体 关系补全",
    "会话状态换出": "恢复进度 缓存 读盘 重新计算 会话状态 闲置",
    "低秩适配": "微调 训练参数 口吻 训练权重",
    "上下文窗口": "上下文 聊天记录 历史对话 漏看 输入长度",
    "说话人分离": "发言人 说话人 区分人声",
    "模型评测": "评测 基准测试 排行榜 benchmark",
    "混合专家模型": "路由专家 激活参数 专家路由 子网络",
    "向量索引": "相似商品 相似图片 商品 同款 相似搜索 近邻 语义搜索 语义检索",
    "接口限流": "429 配额 请求频率 调用次数",
    "本地推理": "本地模型 端侧 本地运行 内存 离线模型",
    "MCP 工具发现": "工具列表 可用工具 发现工具 连接工具",
    "文档版面解析": "版面 识字 双栏 扫描件 排版错乱",
    "最小权限": "权限 授权 沙箱 只读",
    "模型量化": "量化 4bit 4位 位宽 比特 模型压缩 低精度",
    "推理预算": "深度思考 思考 推理成本 推理开销 推理时间",
    "检索增强生成": "知识库 引用依据 知识检索 引用来源",
    "多智能体协作": "分工 协作 角色分配 多个助手",
    "推理调度": "调度 排队 高并发 吞吐量 批处理 首字",
    "命令行助手": "终端 命令行 shell cli",
    "语音识别": "听写 转文字 字幕 同音字 转录",
    "结构化输出": "字段 填表 json 表单 数据格式",
    "分词与词元": "分词 token tokens 字数 计数单位",
    "工具调用": "调用工具 执行工具 调用函数",
    "语音轮次判断": "打断 插话 抢话 停顿 静音 抢答",
    "多模态输入": "多模态 看图 识图 照片 图片 图文理解 视觉编码",
    "工作流": "自动化 串联 串起来 自动处理 业务流程",
}


@lru_cache
def related_words():
    mapping = []
    for concept, lesson in writing.library().items():
        all_terms = set(VOCABULARY.get(concept, "").split()) | {concept} | set(lesson.terms)
        for term in sorted(all_terms, key=lambda s: (-len(s), s)):
            if len(term) > 40:
                continue
            pat = re.escape(term)
            if term[0].isascii() and term[0].isalnum():
                pat = r"(?<![a-z0-9])" + pat
            if term[-1].isascii() and term[-1].isalnum():
                pat += r"(?![a-z0-9])"
            mapping.append((concept, re.compile(pat, re.I), term == concept or term in lesson.terms))
    return mapping


def cues(q):
    """At most one small ranking bonus per concept. Keep raw cosines for display."""
    candidates = {}
    for concept, pattern, technical in related_words():
        if match := pattern.search(q):
            bonus = 0.16 if technical else 0.11
            if concept not in candidates or candidates[concept][0] < bonus:
                candidates[concept] = (bonus, match[0])
    return candidates
