"""每日内容交付主流水线。

产出（全部真实落盘，不含占位）：
  reports/YYYY-MM-DD/brief.md          今日情报报告
  topics/today_pool.json               选题库
  drafts/x/*.md                        X 候选稿 + 审核结果
  drafts/xiaohongshu/*.md              小红书稿 + 6 张绘图提示词
  engagement/YYYY-MM-DD.md             真人互动参考
  logs/usage-*.json                    真实 token 用量
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from aici import config, create, review, store  # noqa: E402
from aici.llm import client_from_env  # noqa: E402


def bj_today() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=8)).strftime("%Y-%m-%d")


def facts_of(note: dict) -> str:
    keys = ["what", "why_now", "problem_solved", "mechanism", "how_to_use",
            "cases", "limits", "business", "analogy", "angle_hook"]
    return json.dumps({k: note.get(k) for k in keys if note.get(k)}, ensure_ascii=False)


def save_draft(path: Path, title: str, body: str, meta: dict) -> None:
    config.assert_writable_target(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"# {title}\n\n<!-- meta\n{json.dumps(meta, ensure_ascii=False, indent=1)}\n-->\n\n{body}\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> int:
    config.ensure_dirs()
    config.apply_cache_env()
    st = store.Store()
    day = bj_today()
    client = client_from_env(max_calls=160)

    notes = []
    for f in sorted((ROOT / "knowledge").glob("note-*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            if d.get("status") == "PASS":
                notes.append(d)
        except Exception:  # noqa: BLE001
            continue
    if not notes:
        print("BLOCKED: 没有可用研究笔记，先跑 build_topics.py")
        return 1
    print(f"可用研究笔记 {len(notes)} 篇")

    # ---------- C. X 稿件 ----------
    x_dir = ROOT / "drafts" / "x"
    x_produced = 0
    for ni, note in enumerate(notes[:3], 1):
        src = note.get("source_item", {})
        res = create.gen_x_posts(client, note)
        if res.get("status") != "PASS":
            print(f"X 生成失败 note{ni}: {res.get('error')}")
            continue
        facts = facts_of(note)
        for pi, post in enumerate(res["posts"][:5], 1):
            text = f"{post.get('hook','')}\n\n{post.get('body','')}"
            rv = review.review(client, text, facts, platform="X")
            rec = {
                "topic": src.get("title", "")[:80],
                "source_url": src.get("url", ""),
                "angle": post.get("angle", ""),
                "review_total": rv.get("total"),
                "review_verdict": rv.get("verdict"),
                "gate": review.gate(rv.get("total", 0), rv.get("verdict", "")),
                "issues": rv.get("issues", []),
                "unverified_numbers": rv.get("rule_check", {}).get("unverified_numbers", []),
                "reason": rv.get("reason", rv.get("error", "")),
                "takeaway": post.get("takeaway", ""),
                "risk": post.get("risk", ""),
                "generated_at": store.now_iso(),
            }
            stem = f"{day}-n{ni}-{post.get('angle','x')}-{pi}"
            save_draft(x_dir / f"{stem}.md", post.get("hook", "X 帖子"), text, rec)
            x_produced += 1
            print(f"  X[{x_produced}] {rec['review_verdict']} {rec['review_total']} {post.get('angle')}")
        if x_produced >= 5:
            break

    # ---------- D. 小红书 ----------
    xhs_dir = ROOT / "drafts" / "xiaohongshu"
    xhs_note = notes[0]
    xhs = create.gen_xhs(client, xhs_note)
    xhs_meta: dict = {"status": xhs.get("status")}
    if xhs.get("status") == "PASS":
        body_parts = [xhs.get("opening", ""), "", xhs.get("body", "")]
        cards = xhs.get("cards", [])
        full_text = "\n".join(body_parts) + "\n" + "\n".join(
            f"{c.get('no')}. {c.get('title')} {c.get('content')}" for c in cards
        )
        rv = review.review(client, full_text, facts_of(xhs_note), platform="小红书")
        xhs_meta.update({
            "cover_title": xhs.get("cover_title", ""),
            "review_total": rv.get("total"),
            "review_verdict": rv.get("verdict"),
            "gate": review.gate(rv.get("total", 0), rv.get("verdict", "")),
            "issues": rv.get("issues", []),
            "reason": rv.get("reason", ""),
            "cards_count": len(cards),
            "source_url": xhs_note.get("source_item", {}).get("url", ""),
        })
        md = [f"# {xhs.get('cover_title','')}", "", "## 前 3 行（首屏）", "", xhs.get("opening", ""),
              "", "## 正文", "", xhs.get("body", ""), "", "## 6 张图文卡片", ""]
        for c in cards:
            md += [
                f"### 图 {c.get('no')}｜{c.get('title','')}",
                f"- 卡片文案：{c.get('content','')}",
                f"- 画面：{c.get('visual','')}",
                f"- 绘图提示词：`{c.get('prompt','')}`",
                "",
            ]
        md += ["## 行动建议", "", xhs.get("action", ""), "", "## 标签", "",
               " ".join(xhs.get("hashtags", [])), "", "## 审核结论", "",
               f"- 评分：{rv.get('total')} / 100 → {xhs_meta['gate']}",
               f"- 依据：{rv.get('reason','')}", ""]
        save_draft(xhs_dir / f"{day}-xhs.md", xhs.get("cover_title", "小红书"), "\n".join(md), xhs_meta)
        print(f"  小红书 {xhs_meta['review_verdict']} {xhs_meta['review_total']} cards={len(cards)}")
    else:
        print(f"小红书生成失败: {xhs.get('error')}")
        xhs_meta["error"] = xhs.get("error")

    # ---------- E. 真人互动参考 ----------
    st_items = st.load_items()
    cand = [i for i in st_items if i.get("heat_evidence") and i.get("source") in ("Hacker News",)]
    cand.sort(key=lambda x: (x.get("metrics") or {}).get("points") or 0, reverse=True)
    eng = create.gen_engagement(client, cand[:20], n=10)
    eng_md = [f"# 真人互动参考 · {day}", "",
              "> 仅作参考。不自动评论、点赞、关注、转发。", ""]
    if eng.get("status") == "PASS":
        for i, p in enumerate(eng["picks"], 1):
            eng_md += [
                f"## {i}. {p.get('title','')}",
                f"- 链接：{p.get('url','')}",
                f"- 来源：{p.get('source','')}　热度：{p.get('heat','')}",
                f"- 背景：{p.get('background','')}",
                f"- 需要补充的知识：{p.get('knowledge','')}",
                f"- 我的评论方向：{p.get('comment_angle','')}",
                f"- 为什么值得我说话：{p.get('why_me','')}",
                "",
            ]
        eng_status = "PASS"
        print(f"  互动参考 {len(eng['picks'])} 条")
    else:
        eng_md += [f"生成失败：{eng.get('error')}"]
        eng_status = "FAIL"
        print(f"互动参考失败: {eng.get('error')}")
    st.save_text(f"engagement/{day}.md", "\n".join(eng_md))

    # ---------- 用量 ----------
    usage = client.usage.as_dict()
    st.save_json(f"logs/usage-{day}.json", usage)
    st.save_json("logs/usage-latest.json", usage)
    print("LLM 用量:", json.dumps(usage, ensure_ascii=False))

    print(json.dumps({
        "x_drafts": x_produced,
        "xhs": xhs_meta.get("status"),
        "engagement": eng_status,
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
