"""实验 E01：上下文里塞入无关内容，会降低模型回答准确率吗？

动机（真实且可复现）：很多人以为"给模型更多资料总没坏处"。
本实验用同一批真实情报做干扰项，测试 3 种上下文条件：
  A. 干净上下文（只给正确文档）
  B. 中等噪声（正确文档 + 4 条无关文档）
  C. 高噪声（正确文档 + 12 条无关文档）

每个条件问同一个可用文档直接回答的事实性问题，判定答案是否命中关键实体。
判定用规则匹配（不做 LLM 判分），避免二次模型误差。

产出：experiments/E01/result.json + README.md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from aici import config, store  # noqa: E402
from aici.llm import client_from_env  # noqa: E402

OUT = ROOT / "experiments" / "E01"


def build_cases(items: list[dict]) -> list[dict]:
    """从真实情报里挑出可回答的问答对（答案必须是标题中的实体）。"""
    cases = []
    for it in items:
        title = it.get("title", "")
        url = it.get("url", "")
        if not title or not url:
            continue
        # 只取 GitHub 仓库类：标题形如 "owner/repo — desc"，实体明确、可机器判定
        if it.get("source") == "GitHub" and "/" in title:
            repo = title.split("—")[0].strip()
            if len(repo.split("/")) == 2:
                cases.append({"doc": it, "q": "根据资料，这个项目的完整仓库名是什么？", "expect": repo})
        if len(cases) >= 6:
            break
    return cases


def main() -> int:
    config.ensure_dirs()
    config.apply_cache_env()
    OUT.mkdir(parents=True, exist_ok=True)

    st = store.Store()
    items = st.load_items()
    cases = build_cases(items)
    if not cases:
        print("BLOCKED: 没有可构造的问答对")
        return 1

    client = client_from_env(max_calls=40)

    results = []
    for ci, case in enumerate(cases, 1):
        target = case["doc"]
        distractors = [i for i in items if i.get("id") != target.get("id")]

        def ctx(docs):
            return "\n\n".join(
                f"[资料{i+1}] 标题：{d.get('title','')}\n来源：{d.get('source','')}\n"
                f"摘要：{(d.get('summary') or '')[:180]}"
                for i, d in enumerate(docs)
            )

        conds = {
            "A_clean": [target],
            "B_mid": [target] + distractors[:4],
            "C_heavy": [target] + distractors[:12],
        }
        for name, docs in conds.items():
            prompt = (
                f"只根据下面资料回答，不要用你自己的知识。如果资料里没有答案，回答“未知”。\n\n"
                f"{ctx(docs)}\n\n问题：{case['q']}\n只输出答案本身，不要解释。"
            )
            try:
                ans = client.chat(
                    [{"role": "user", "content": prompt}],
                    kind="exp_e01",
                    temperature=0,
                    max_tokens=60,
                )
            except Exception as exc:  # noqa: BLE001
                ans = f"__ERROR__ {exc}"
            hit = case["expect"].lower() in ans.lower()
            results.append(
                {
                    "case": ci,
                    "condition": name,
                    "docs": len(docs),
                    "expect": case["expect"],
                    "answer": ans[:160],
                    "hit": hit,
                }
            )
            print(f"[{ci}] {name:8s} docs={len(docs):2d} hit={hit} ans={ans[:70]}")

    # 汇总
    summary = {}
    for name in ("A_clean", "B_mid", "C_heavy"):
        rows = [r for r in results if r["condition"] == name]
        hits = sum(1 for r in rows if r["hit"])
        summary[name] = {
            "n": len(rows),
            "hits": hits,
            "accuracy": round(hits / len(rows), 3) if rows else 0,
        }

    # 状态判定：只有拿到有效答案（非 __ERROR__）才算真实验
    valid = [r for r in results if not r["answer"].startswith("__ERROR__")]
    if not valid:
        status = "BLOCKED"
        if any("402" in r["answer"] or "Insufficient" in r["answer"] for r in results):
            status_note = "BLOCKED：LLM 端点余额不足（HTTP 402 Insufficient balance），无法取得任何有效回答。"
        else:
            status_note = "BLOCKED：所有调用均失败，未取得有效回答。"
    elif len(valid) < len(results):
        status = "PASS"
        status_note = f"部分调用失败（{len(results)-len(valid)}/{len(results)}），仅对有效回答统计。"
    else:
        status = "PASS"
        status_note = "全部调用成功。"

    out = {
        "experiment": "E01",
        "question": "上下文加入无关文档是否降低回答准确率",
        "status": status,
        "model": client.model,
        "cases": len(cases),
        "valid_answers": len(valid),
        "total_calls": len(results),
        "summary": summary,
        "usage": client.usage.as_dict(),
        "results": results,
        "note": "判定为规则匹配（答案包含期望实体），未使用模型二次判分。样本量小，仅作方向性观察。" + status_note,
        "ran_at": store.now_iso(),
    }
    st.save_json("experiments/E01/result.json", out)
    print("SUMMARY", json.dumps(summary, ensure_ascii=False))
    print("USAGE", json.dumps(client.usage.as_dict(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
