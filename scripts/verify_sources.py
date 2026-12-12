from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from aici import config, store, verify  # noqa: E402
from aici.http import Fetcher  # noqa: E402


def main() -> int:
    config.ensure_dirs()
    config.apply_cache_env()
    st = store.Store()
    items = st.load_items()

    # 只验证有外链且来源为社区/媒体的条目（官方 RSS 与 arXiv 可信度高，抽验）
    target = [i for i in items if i.get("url", "").startswith("http")]
    target.sort(key=lambda x: x.get("published_at") or "", reverse=True)

    f = Fetcher(timeout=25, retries=1, min_interval=0.6)
    res = verify.verify_batch(f, target, max_items=24)
    st.save_json("research/verification.json", res)
    print(json.dumps(res["summary"], ensure_ascii=False), "checked=", res["checked"])
    for r in res["results"][:10]:
        print(f"{r['status']:10s} overlap={r['overlap']:.2f} {r['host'][:30]:30s} {r['title'][:55]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
