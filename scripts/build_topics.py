"""选题流水线：评分 → Top10 选题池 → 3 个重点深研。

可重复执行（幂等）：同一个情报不会重复深研（按 url_fp 去重）。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from aici import config, research, scoring, store  # noqa: E402
from aici.llm import client_from_env  # noqa: E402

DEEP_COUNT = 3
TOPIC_COUNT = 10
POOL_THRESHOLD = 80.0


def main() -> int:
    config.ensure_dirs()
    config.apply_cache_env()
    st = store.Store()

    items = st.load_items()
    if not items:
        print("没有情报，先跑 collect_once.py")
        return 1

    # 用验证结果提升可信度
    vpath = config.project_root() / "research" / "verification.json"
    verified_urls = set()
    if vpath.exists():
        v = json.loads(vpath.read_text(encoding="utf-8"))
        verified_urls = {r["url"] for r in v.get("results", []) if r["status"] == "VERIFIED"}
    for it in items:
        if it.get("url") in verified_urls:
            it["credibility"] = "high"
            it["verification"] = "VERIFIED"

    # 北京时间展示
    for it in items:
        it["published_at_bj"] = store.bj_time(it.get("published_at"))

    ranked = scoring.rank(items, top_k=TOPIC_COUNT)
    pool, backup = [], []
    for i, it in enumerate(ranked, 1):
        rec = {
            "rank": i,
            "id": it.get("id"),
            "title": it.get("title"),
            "url": it.get("url"),
            "source": it.get("source"),
            "published_at": it.get("published_at"),
            "published_at_bj": it.get("published_at_bj"),
            "credibility": it.get("credibility"),
            "heat_evidence": it.get("heat_evidence"),
            "metrics": it.get("metrics"),
            "score": it["score"],
            "status": "重点研究池" if it["score"]["total"] >= POOL_THRESHOLD else "备选池",
        }
        (pool if rec["status"] == "重点研究池" else backup).append(rec)

    st.save_json("topics/today_pool.json", {"generated_at": store.now_iso(), "pool": pool, "backup": backup})
    print(f"选题池: 重点 {len(pool)} 条 / 备选 {len(backup)} 条 (阈值 {POOL_THRESHOLD})")

    # 深研：优先重点池，不足则从高分备选补足
    deep_targets = ranked[:DEEP_COUNT]
    client = client_from_env(max_calls=60)

    existing = {}
    kdir = config.project_root() / "knowledge"
    for f in kdir.glob("note-*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            existing[d.get("source_item", {}).get("url", "")] = f
        except Exception:  # noqa: BLE001
            continue

    done = 0
    for it in deep_targets:
        if it.get("url") in existing:
            print(f"跳过（已深研）: {it['title'][:60]}")
            done += 1
            continue
        print(f"深研中: {it['title'][:70]}")
        note = research.research_item(client, it)
        if note.get("status") != "PASS":
            print(f"  FAIL: {note.get('error')}")
            st.save_json(f"knowledge/note-fail-{it.get('id','x')[:40]}.json", note)
            continue
        note["published_at_bj"] = it.get("published_at_bj")
        st.save_json(f"knowledge/note-{it.get('id','x')[:50]}.json", note)
        st.save_text(f"knowledge/note-{it.get('id','x')[:50]}.md", research.to_markdown(note, it))
        done += 1
        print(f"  PASS 置信度={note.get('confidence')} 缺口={len(note.get('facts_gap') or [])}")

    usage = client.usage.as_dict()
    st.save_json("logs/usage-topics.json", usage)
    print("LLM 用量:", json.dumps(usage, ensure_ascii=False))
    return 0 if done else 1


if __name__ == "__main__":
    raise SystemExit(main())
