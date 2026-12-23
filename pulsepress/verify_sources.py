"""Perform a reproducible, credential-free collection in a disposable SQLite store."""

import argparse
import json
import os
import tempfile
from collections import Counter
from pathlib import Path


def verify(path, repeat, *, initial=False):
    os.environ.update(PULSE_DATABASE_URL="", PULSE_DATA=str(path), PULSE_ENABLE_PAID="", SEARCH_API_KEY="")
    import collection_history
    import collector
    import db as d
    import monitor
    import source_access

    if d.DATA != Path(path).resolve() or d.engine.dialect.name != "sqlite":
        raise RuntimeError("来源检测仅允许使用隔离的临时数据库")
    d.init()
    if initial:
        with d.engine.begin() as c:
            selected = collection_history.group(c, collection_history.INITIAL)
            c.execute(d.sources.update().values(enabled=d.sources.c.id.in_(selected)))
    runs = []
    for _ in range(repeat):
        error = None
        try:
            if initial:
                collector.collect(force=True, scope=collection_history.INITIAL, source_ids=selected)
            else:
                collector.collect(force=True)
        except (ValueError, RuntimeError) as exc:
            error = str(exc)
        with d.engine.connect() as c:
            all_sources = monitor.metadata(c)
            sources = [s for s in all_sources if s["enabled"] and s["kind"] not in ("search", "custom")]
            totals = monitor.overview(sources)
            counts = {
                t.name: c.scalar(d.sa.select(d.sa.func.count()).select_from(t))
                for t in [d.raw, d.events, d.observations]
            }
            totals["routes"] = dict(
                Counter(s["check"].get("host") for s in sources if s["check"].get("qualified"))
            )
            totals["added"] = sum(s["check"].get("added", 0) for s in sources)
            totals["repeated"] = sum(s["check"].get("repeated", 0) for s in sources)
            recent = d.rows(c, d.batches, order=d.batches.c.id.desc(), limit=1)
            batch = collection_history.compare(c, recent[0]["id"]) if recent else None
            runs.append(
                dict(
                    at=d.now(),
                    summary=totals | counts,
                    error=error,
                    batch=batch,
                    access=source_access.report(c),
                )
            )
    d.engine.dispose()
    return dict(runs=runs, sources=sources, initial=initial)


def describe_run(index, run):
    batch = run.get("batch")
    if not batch:
        return [f"- 第 {index} 轮没有完成批次记录。"]
    info = batch["current"]["summary"]
    failed = "，".join(f"{k} {v} 个" for k, v in info["problems"].items()) or "无"
    result = [
        f"- 第 {index} 轮未取得可用条目的订阅（按原因统计）为 {failed}。触发重试 {info['retried']} 个，重试后有数据 {info['recovered_on_retry']} 个。"
    ]
    if batch["previous"]:
        changed = [r["name"] + " " + r["change"] for r in batch["items"] if r["change"] != "无变化"]
        result.append("  - 相对上轮的状态变化为 " + ("、".join(changed) or "无") + "。")
    return result


def access_lines(result):
    final = result["runs"][-1]["access"]
    hosts = final["proxy_hosts"]
    lines = [
        "## 原有订阅的主地址与备用",
        "",
        f"本轮主地址有数据 {final['direct']} 个，只有备用可用 {final['backup']} 个，无合格数据 {final['no_data']} 个。",
        "",
        "仅将实际收到云代理 403 的内置域名列在这里。上游 HTTP 403、限流和空数据分别记录。此次共 "
        + str(len(hosts))
        + " 个。",
        "",
        *([*["- " + h for h in hosts], ""] if hosts else []),
    ]
    if result["initial"]:
        lines.extend(["仅检测原有订阅。不采集其他渠道或统计间接线索。", ""])
    else:
        lines.extend(
            [
                "相关线索来自其他已署名目录，按目标 URL 去重，不计入主地址或备用成功。微软线索来自 Microsoft Research。论文编号指向 arXiv，可能涉及 cs.AI 以外的研究方向。",
                "",
            ]
        )
    lines.extend(
        [
            "| 订阅 | 主地址 | 主地址结果 | 备用地址 | 备用结果 | 相比上次 | 相关线索 |",
            "|---|---|---|---|---|---|---:|",
        ]
    )
    leads = {s["id"]: s["leads"] for s in result["sources"]}
    for item in final["items"]:
        now = item["latest"] or {}
        state = now.get("label", "未检测")
        if now.get("http"):
            state += " " + str(now["http"])
        other = "—"
        if now.get("alternate_code"):
            other = (
                ("有数据" if now["backup"] else now.get("alternate_label") or "无合格数据")
                + " "
                + str(now.get("alternate_http") or "")
            )
        previous = item["previous"]
        change = (
            "主地址恢复" if item["recovered"] else ("原为" + previous["label"] if previous else "无上次记录")
        )
        count = leads.get(item["id"], 0) if not result["initial"] else "—"
        lines.append(
            f"| {item['name']} | {item['host']} | {state} | {now.get('alternate_host') or '—'} | {other} | {change} | {count} |"
        )
    return lines


def report(result):
    data = result["runs"][-1]
    flags = "--initial " if result["initial"] else ""
    destination = "initial-report.md" if result["initial"] else "SOURCE_REPORT.md"
    totals = data["summary"]
    out = [
        "# 公开来源实测",
        "",
        f"检测结束于 {data['at']}。运行 `python verify_sources.py {flags}--repeat {len(result['runs'])} --markdown {destination}` 可重测。使用独立空库，关闭付费搜索，逐轮重新请求。报告只列公开地址、样本链接和汇总。",
        "",
        "| 北京时间 | 有条目的订阅 | 主地址 | 备用 | 无匹配 | 失败 | 新增 | 去重 | 情报总数 | 事件总数 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for run in result["runs"]:
        s = run["summary"]
        out.append(
            f"| {run['at']} | {s['available']}/{s['enabled']} | {s['direct']} | {s['fallback']} | {s['empty']} | {s['failed']} | {s['added']} | {s['repeated']} | {s['raw_items']} | {s['events']} |"
        )
    out.extend(
        [
            "",
            "## 最近一轮的计数口径",
            "",
            f"- 按发布主体去重后有 {len(totals['publishers'])} 个。归并同机构的多个项目与登记渠道，排除目录、聚合、周报和用户订阅。其中 {len(totals['recent_publishers'])} 个带有最近 30 天的明确发布日期，单有更新时间的记录未计入这项。",
            "- " + "、".join(totals["publishers"]),
            f"- 有效下载主机 {len(totals['hosts'])} 个。"
            + "、".join(f"{h}（{n} 个订阅）" for h, n in sorted(totals["routes"].items())),
            "- 同一网站可以托管多个独立团队的项目。发布主体数量只描述覆盖面，不代表每条消息都经过独立交叉核验。可读取目录也不代表其引用的原文可达。",
            "- 样本链接指向订阅中解析的内容。最后一列单独保留主地址的错误。代理拒绝连接无法说明站点自身的运行状态。单项来源需解析出合格条目才计入可用。",
            "",
            "## 逐轮对照",
            "",
            *[line for index, run in enumerate(result["runs"], 1) for line in describe_run(index, run)],
            "",
            *access_lines(result),
            "",
            "## 逐源结果",
            "",
            "不读取候选以外的其他订阅。"
            if result["initial"]
            else "EMNLP、Findings 和 ACL 的 2026 论文选读仅读取各目录开头 192 KiB，保留前 12 条完整记录，不代表全卷或时间排序。",
            "",
            "| 订阅 | 主体 | 类别 | 归属 | 结果 | 读取主机 | HTTP | 毫秒 | 条数 | 最新明确发布日期 | 样本 | 说明 |",
            "|---|---|---|---|---|---|---:|---:|---:|---|---|---|",
        ]
    )
    for src in result["sources"]:
        check = src["check"]
        samples = check.get("samples") or []
        sample = f"[查看]({samples[0]})" if samples else "—"
        status = check.get("status_code") or "—"
        if check.get("code") == "proxy_denied":
            status = "代理 403"
        out.append(
            f"| [{src['name']}]({src['url']}) | {src['owner']} | {src['category']} | {src['attribution']} | {src['status']} | {check.get('host', '—')} | {status} | {check.get('ms', '—')} | {src['count']} | {(check.get('newest') or '—')[:10]} | {sample} | {src['error'] or '—'} |"
        )
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, choices=(1, 2), default=1)
    parser.add_argument("--minimum", type=int, help="发布主体数量下限，默认全量 15，原有订阅 0")
    parser.add_argument(
        "--initial", action="store_true", help="只复测原有订阅，任一主地址没有返回合格条目时退出码为 1"
    )
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = verify(tmp, args.repeat, initial=args.initial)
    if args.markdown:
        args.markdown.write_text(report(result), encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for run in result["runs"]:
        s = run["summary"]
        print(
            f"{run['at']} · 有效 {s['available']}/{s['enabled']} · 主体 {len(s['publishers'])} · 主机 {len(s['hosts'])} · 新增 {s['added']} · 情报 {s['raw_items']} · 事件 {s['events']}"
        )
        if args.initial:
            access = run["access"]
            print(
                f"主地址 {access['direct']}/{access['enabled']} · 仅备用 {access['backup']} · 无合格数据 {access['no_data']} · 主地址恢复 {access['recovered']}"
            )
            if access["proxy_hosts"]:
                print("本轮云代理明确拒绝的域名", ", ".join(access["proxy_hosts"]))
    minimum = args.minimum if args.minimum is not None else (0 if args.initial else 15)
    if any(
        len(run["summary"]["publishers"]) < minimum
        or run["error"]
        or (args.initial and run["access"]["direct"] != run["access"]["enabled"])
        for run in result["runs"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
