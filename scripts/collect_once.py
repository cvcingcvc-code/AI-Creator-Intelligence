from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from aici import collectors, config, store  # noqa: E402
from aici.http import Fetcher  # noqa: E402


def main() -> int:
    config.ensure_dirs()
    config.apply_cache_env()
    f = Fetcher(timeout=30, retries=2)
    st = store.Store()

    batches = {}
    batches["hn"] = collectors.fetch_hn(f, limit=40, query="AI")
    batches["github"] = collectors.fetch_github(f, per_page=30)
    batches["hf"] = collectors.fetch_hf(f, limit=25)
    batches["arxiv"] = collectors.fetch_arxiv(f, max_results=25)
    off, off_status = collectors.fetch_official(f, per_feed=5)
    batches["official"] = off

    flat = [it for v in batches.values() for it in v]
    print(json.dumps({k: len(v) for k, v in batches.items()}, ensure_ascii=False))
    print("official_status", json.dumps(off_status, ensure_ascii=False))
    print("fetch_log", json.dumps(f.log.summary(), ensure_ascii=False))
    print("total_raw", len(flat))

    added = st.append_items(flat)
    print("added_new", added, "total_in_db", len(st.load_items()))

    # 落原始快照，便于审计
    st.save_json(
        "research/raw_snapshot.json",
        {
            "collected_at": store.now_iso(),
            "counts": {k: len(v) for k, v in batches.items()},
            "official_status": off_status,
            "fetch_summary": f.log.summary(),
            "fetch_entries": f.log.entries,
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
