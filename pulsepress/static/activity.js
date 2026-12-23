/* Batch-level readings are discrete observations. Never interpolate or pool platforms. */
const activityDefault = () => ({ kind: "github", days: 7, industry: "", direction: "", q: "", page: 1 });
let activityFilter = activityDefault(),
  board,
  activityRef = 0;
const readTime = (s) => s.slice(5, 19).replace("T", " ");
const readDelta = (v) => (v === null ? "单次读数" : v === 0 ? "持平" : v > 0 ? "增加 " + v : "减少 " + -v);
function activityLine(x, days, inside = false) {
  const b = btn("查看读数", "measure:" + x.id + ":" + days + "," + x.until + ",1", "link");
  const title = x.topic && !inside ? btn(x.title, "topic:" + x.topic, "title") : `<b>${esc(x.title)}</b>`;
  const when =
    x.delta === null
      ? readTime(x.last)
      : readTime(x.first) +
        " 至 " +
        (x.first.slice(0, 10) === x.last.slice(0, 10) ? x.last.slice(11, 19) : readTime(x.last));
  const text = x.delta === null ? "单个时刻" : x.samples + " 次读取";
  return `<article class="reading">
 <div>${title}${sub(x.metric + " · " + when + " · " + text)}</div>
 <div>${x.delta === null ? "" : `<small>${x.initial} → </small>`}<strong>${x.value}</strong>
 ${tag(readDelta(x.delta), x.delta === null ? "" : x.delta > 0 ? "blue" : x.delta < 0 ? "orange" : "")}</div>${b}</article>`;
}
function activityRows() {
  if (!board) return blank("正在读取记录…");
  const data = board;
  const stats = Object.entries(data.stats)
    .map(([label, n]) => `<span>${label === "单次" ? "仅一次" : label} <b>${n}</b></span>`)
    .join("");
  const next = data.page < data.pages ? btn("下一页", "activityPage:" + (data.page + 1), "link") : "";
  const prev = data.page > 1 ? btn("上一页", "activityPage:" + (data.page - 1), "link") : "";
  const empty =
    activityFilter.q || activityFilter.industry || activityFilter.direction
      ? "没有符合筛选的记录。"
      : "所选时间内暂无可核对的" + data.metric + "。首次收到读数后只显示当次值。";
  return `<div class="measureStats">${stats}</div>${sub("变化幅度大的条目排在前面。上方统计包含所有变化方向。")}
 ${data.items.map((x) => activityLine(x, data.days)).join("") || blank(empty)}
 <div class="spread bookPages">${sub("共 " + data.total + " 条　·　截至 " + longDate(data.end))}
 <div class="actions">${prev}${data.pages > 1 ? tag(data.page + " / " + data.pages) : ""}${next}</div></div>`;
}
function activityPanel() {
  const f = activityFilter;
  return panel(
    "公开互动记录",
    `<div id="activityControls">
 <div class="actions narrow">
 ${optionsFor(
   "activityKind",
   "数据平台",
   [
     ["github", "GitHub"],
     ["hn", "Hacker News"],
   ],
   f.kind,
 )}
 ${optionsFor(
   "activityDays",
   "采集时段",
   [
     [1, "近 24 小时"],
     [7, "近 7 天"],
     [30, "近 30 天"],
   ],
   f.days,
 )}
 ${optionsFor("activityIndustry", "所属行业", [["", "全部行业"], ...S.industries.map((s) => s.name)], f.industry)}
 ${optionsFor("activityDirection", "读数变化", [["", "全部变化"], "增加", "减少", "持平", ["单次", "仅一次"]], f.direction)}
 </div><div class="actions">
 <input id="activitySearch" type="search" class="grow" placeholder="搜索来源或标题" aria-label="搜索互动记录" maxlength="160" value="${esc(f.q)}">
 ${btn("查询", "activityPage:1", "primary", "search")}${btn("重置", "activityReset", "link")}
 </div></div>
 <div id="activityRows">${activityRows()}</div>` +
      sub(
        "按北京时间记录实际收到的计数。缓存可能滞后，304 响应不新增读数。表态和积分都不能代表独立人数、全网热度或公众态度。",
      ),
    btn("采集记录", "collections", "link"),
    "trend",
  );
}
async function loadActivity(filters = activityFilter) {
  const ref = ++activityRef;
  const data = await api("activity?" + new URLSearchParams(filters));
  if (ref !== activityRef || page !== 2) return;
  board = data;
  activityFilter = { ...filters, page: data.page };
  if ($("#activityRows")) $("#activityRows").innerHTML = activityRows();
}
function currentActivity(at = 1) {
  return {
    kind: $("#activityKind").value,
    days: +$("#activityDays").value,
    industry: $("#activityIndustry").value,
    direction: $("#activityDirection").value,
    q: $("#activitySearch").value.trim(),
    page: at,
  };
}
const emojis = {
  "+1": "拇指向上",
  "-1": "拇指向下",
  laugh: "笑脸",
  hooray: "庆祝",
  confused: "困惑",
  heart: "爱心",
  rocket: "火箭",
  eyes: "眼睛",
};
function breakdown(point, kind) {
  if (kind === "hn") return sub(point.comments === null ? "未取得评论数" : "评论 " + point.comments + " 条");
  if (!point.breakdown) return sub("仅取得可用总数，缺少可核对的分项。");
  return `<div class="buckets">${Object.entries(emojis)
    .map(([key, label]) => `<span>${label} <b>${point.breakdown[key]}</b></span>`)
    .join("")}</div>`;
}
function dots(items) {
  const rows = items.slice().reverse();
  const start = Date.parse(rows[0].created),
    end = Date.parse(items[0].created);
  if (start === end) return sub("仅有一个采集时刻，无法判断变化。");
  const peak = Math.max(...rows.map((x) => x.value), 1);
  const media = rows
    .map(
      (x) =>
        `<circle cx="${15 + ((Date.parse(x.created) - start) / (end - start)) * 570}" cy="${107 - (x.value * 91) / peak}" r="5"><title>${readTime(x.created) + " · " + x.value}</title></circle>`,
    )
    .join("");
  return `<div class="observed">
 <small>${peak}</small><svg viewBox="0 0 600 120" role="img" aria-label="本页按采集时间排列的读数，下方有精确数值"><path d="M0 16H600 M0 61H600 M0 107H600" stroke="var(--line)" stroke-width="1.5"/>${media}</svg>
 <small>0</small></div>
 <div class="spread"><small>${readTime(rows[0].created)}</small><small>${readTime(items[0].created)}</small></div>`;
}
async function measure(identifier, payload) {
  const [days, until, page] = payload.split(",");
  const r = await api("activity/" + identifier + "?" + new URLSearchParams({ days, until, page }));
  const latest = r.items[0];
  const go = (to) => "measure:" + identifier + ":" + [days, r.until, to].join(",");
  const nav = `<div class="actions">${r.page > 1 ? btn("较新", go(r.page - 1), "link") : ""}${r.pages > 1 ? tag(r.page + " / " + r.pages) : ""}${r.page < r.pages ? btn("较早", go(r.page + 1), "link") : ""}</div>`;
  show(
    "互动读数",
    panel(
      r.title,
      sub(
        r.metric +
          " · " +
          (r.kind === "hn" ? "讨论串" : "发布记录") +
          " #" +
          r.target +
          " · " +
          longDate(r.start) +
          " 至 " +
          longDate(r.end) +
          " · 北京时间",
      ) +
        `<div class="actions">${link("回到原始条目", r.url)}${r.topic ? btn("查看选题", "topic:" + r.topic, "link") : ""}</div>` +
        sub("共 " + r.total + " 次读取，图中仅显示本页实际收到的值。缓存可能滞后。") +
        dots(r.items),
    ) +
      panel(
        "各批次读数",
        r.items
          .map((x, i) => {
            const older = r.items[i + 1];
            const diff =
              older && older.created < x.created
                ? tag(x.value === older.value ? "与前次持平" : "比前次" + readDelta(x.value - older.value))
                : "";
            const more = `<div class="actions">${x.batch ? btn("查看批次 #" + x.batch, "batch:" + x.batch, "link") : ""}</div>`;
            return `<details class="sampleRead" ${x === latest ? "open" : ""}><summary>${readTime(x.created)}　<b>${x.value}</b> ${diff}</summary>${breakdown(x, r.kind)}${more}</details>`;
          })
          .join("") +
          sub(
            r.kind === "hn"
              ? "同一篇文章可能有多个讨论串，各自查看。"
              : "分项展示平台原有的表态类型。表态可以撤回，一人也可能用多种表态。",
          ),
        nav,
      ),
  );
}
document.addEventListener("change", (e) => {
  if (e.target.matches("#activityControls select")) loadActivity(currentActivity()).catch((e) => toast(e.message));
});
