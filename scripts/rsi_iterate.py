"""RSI 迭代：读取历史记录 → 产出策略调整建议 → 记录到 strategy/。

严格约束：
- 没有真实运营数据时，绝不编造曝光/涨粉数字。
- 每轮最多 3 条策略调整。
- 只能调整内容策略 / 关键词 / 选题标准 / 模板；不得改安全与发布规则。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from aici import config, store  # noqa: E402
from aici.llm import client_from_env  # noqa: E402

STRATEGY_PATH = ROOT / "strategy" / "strategy.md"
FEEDBACK_PATH = ROOT / "strategy" / "feedback.json"
CHANGELOG_PATH = ROOT / "strategy" / "changelog.md"


def collect_history() -> dict:
    root = ROOT
    drafts = []
    for f in (root / "drafts" / "x").glob("*.md"):
        txt = f.read_text(encoding="utf-8", errors="ignore")
        m = txt.split("<!-- meta", 1)
        meta = {}
        if len(m) > 1:
            try:
                meta = json.loads(m[1].split("-->", 1)[0])
            except Exception:  # noqa: BLE001
                pass
        drafts.append({"file": f.name, "review": meta.get("review_total"),
                       "verdict": meta.get("review_verdict"), "angle": meta.get("angle"),
                       "topic": meta.get("topic")})
    xhs = []
    for f in (root / "drafts" / "xiaohongshu").glob("*.md"):
        xhs.append(f.name)
    published = list((root / "published").glob("**/*")) if (root / "published").exists() else []
    analytics = list((root / "analytics").glob("*.json"))
    return {
        "x_drafts": drafts,
        "xhs_files": xhs,
        "published_count": len([p for p in published if p.is_file()]),
        "analytics_files": [a.name for a in analytics],
    }


def main() -> int:
    config.ensure_dirs()
    config.apply_cache_env()
    st = store.Store()
    hist = collect_history()

    # 读取人工反馈（若存在）
    feedback = {"entries": [], "updated": None}
    if FEEDBACK_PATH.exists():
        try:
            feedback = json.loads(FEEDBACK_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    has_real_metrics = bool(feedback.get("entries")) or bool(hist["analytics_files"])

    client = client_from_env(max_calls=8)
    prompt = f"""这是我账号当前的真实状态数据。请给我最多 3 条可执行的策略调整建议。

【真实数据】
X 稿件数：{len(hist['x_drafts'])}
X 审核分分布：{[d.get('review') for d in hist['x_drafts']]}
角度分布：{[d.get('angle') for d in hist['x_drafts']]}
小红书稿数：{len(hist['xhs_files'])}
已发布记录数：{hist['published_count']}
运营数据文件：{hist['analytics_files']}
人工反馈条目数：{len(feedback.get('entries', []))}

【关键约束】
- 若没有真实运营数据（曝光/点击/涨粉/评论），你不得推断任何效果，只能基于"内容生产结构"给建议。
- 不要给"多发就涨粉"这类废话。
- 每条建议必须说明：改什么、为什么、怎么验证。

输出 JSON：
{{"data_sufficiency":"insufficient|partial|sufficient",
 "observations":["基于现有数据的客观观察（不许含推测性效果判断）"],
 "adjustments":[{{"change":"具体调整","why":"依据","verify":"怎么验证是否有效","scope":"keyword|topic_rule|template|style"}}],
 "next_data_needed":["我需要你提供什么数据才能做真正有效的迭代"]}}"""

    try:
        data = client.chat_json(
            [{"role": "system", "content": "你是内容策略分析师，只根据真实数据说话，绝不编造效果。"},
             {"role": "user", "content": prompt}],
            kind="rsi", temperature=0.4, max_tokens=1800,
        )
    except Exception as exc:  # noqa: BLE001
        data = {"status": "FAIL", "error": str(exc)[:300]}

    adj = (data.get("adjustments") or [])[:3] if isinstance(data, dict) else []

    # 写 strategy.md
    existing = STRATEGY_PATH.read_text(encoding="utf-8") if STRATEGY_PATH.exists() else \
        "# 内容策略\n\n本文件由 RSI 迭代自动维护，只记录基于真实数据的判断。\n"
    block = [
        f"\n## 迭代轮次 {store.now_iso()}\n",
        f"- 数据充分度：{data.get('data_sufficiency', 'UNKNOWN')}",
        f"- 是否存在真实运营数据：{'是' if has_real_metrics else '否'}",
        "\n### 客观观察\n",
    ]
    for o in (data.get("observations") or []):
        block.append(f"- {o}")
    block.append("\n### 调整项（最多 3 条）\n")
    for i, a in enumerate(adj, 1):
        block += [
            f"{i}. **{a.get('change','')}**",
            f"   - 依据：{a.get('why','')}",
            f"   - 验证方式：{a.get('verify','')}",
            f"   - 作用域：{a.get('scope','')}",
        ]
    block.append("\n### 下一步需要的真实数据\n")
    for n in (data.get("next_data_needed") or []):
        block.append(f"- {n}")
    STRATEGY_PATH.write_text(existing + "\n".join(block) + "\n", encoding="utf-8", newline="\n")

    # changelog
    cl = CHANGELOG_PATH.read_text(encoding="utf-8") if CHANGELOG_PATH.exists() else \
        "# 策略变更记录\n\n| 时间 | 类型 | 变更 | 依据 |\n|---|---|---|---|\n"
    rows = [
        f"| {store.now_iso()} | {a.get('scope','')} | {a.get('change','').replace('|','/')} | "
        f"{a.get('why','').replace('|','/')[:80]} |"
        for a in adj
    ]
    CHANGELOG_PATH.write_text(cl + "\n".join(rows) + ("\n" if rows else ""), encoding="utf-8", newline="\n")

    if not FEEDBACK_PATH.exists():
        FEEDBACK_PATH.write_text(json.dumps(
            {"entries": [], "note": "人工填入真实运营数据（曝光/点击/涨粉/评论）后，RSI 才能做有效迭代。",
             "schema": {"date": "YYYY-MM-DD", "platform": "x|xiaohongshu", "post": "文件名",
                        "impressions": 0, "likes": 0, "comments": 0, "follows": 0}},
            ensure_ascii=False, indent=2), encoding="utf-8")

    st.save_json("strategy/last_rsi.json", {"data": data, "has_real_metrics": has_real_metrics,
                                           "history": hist, "usage": client.usage.as_dict()})
    print(f"数据充分度={data.get('data_sufficiency')} 调整项={len(adj)}")
    print(json.dumps(client.usage.as_dict(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
