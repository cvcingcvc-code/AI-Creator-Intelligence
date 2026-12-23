/* Full-history server filters and evidence inspection. */
const radarDefault = () => ({
  q: "",
  industry: "",
  category: "",
  source: 0,
  days: 0,
  evidence: "",
  angle: "",
  order: "时间",
  page: 1,
});
let radarFilter = radarDefault(),
  radarData,
  sourceStatus = "全部",
  sourceQuery = "",
  radarTab = "事件",
  radarRequest = 0;
const sourceStates = ["全部", "原有订阅", "有数据", "待处理", "备用可用", "已停用"];
const healthTone = (s) =>
  ["正常", "未变化"].includes(s) ? "green" : s === "备用可用" ? "blue" : s === "失败" ? "pink" : "orange";
const longDate = (s) => (s ? s.slice(0, 16).replace("T", " ") : "未标注");
const selectedOption = (value, name, current) =>
  `<option value="${esc(value)}" ${String(value) === String(current) ? "selected" : ""}>${esc(name)}</option>`;
const optionsFor = (id, label, values, current) =>
  `<select id="${id}" aria-label="${esc(label)}">${values.map((x) => (Array.isArray(x) ? selectedOption(x[0], x[1], current) : selectedOption(x, x, current))).join("")}</select>`;
const tabButton = (name, action, active) => btn(name, action, active ? "tab active" : "tab");

function sourceSummary() {
  const h = S.source_health;
  return `<div class="sourcebar">
 <div>${tabButton("聚合事件", "radarTab:事件", radarTab === "事件")}${tabButton("信息源管理", "radarTab:来源", radarTab === "来源")}</div>
 <div class="actions">${btn(h.available + " / " + h.enabled + " 可用", "sourceFilter:有数据", "link")}
 ${btn(h.publishers.length + " 个发布主体", "coverage", "link")}
 ${btn(h.failed + " 失败", "sourceFilter:待处理", "link danger")}${btn("采集记录", "collections", "link")}</div></div>`;
}
function filterTools() {
  const f = radarFilter;
  const types = ["新闻", "产品", "论文", "研究", "产业", "开源", "社区", "自定义", "检索"];
  const input = `<input id="query" type="search" class="grow" aria-label="检索事件" maxlength="200" placeholder="检索标题、摘要、署名、DOI、行业或技术…" value="${esc(f.q)}">`;
  return `<div id="radarFilters">
 <div class="actions">${input}${btn("搜索", "search", "primary", "search")}${btn("重置", "radarReset", "link")}</div>
 <div class="actions narrow">${optionsFor("industry", "行业", [["", "全部行业"], ...S.industries.map((s) => s.name)], f.industry)}
 ${optionsFor("category", "类别", [["", "全部类别"], ...types], f.category)}
 ${optionsFor("origin", "来源", [[0, "全部来源"], ...S.sources.map((s) => [s.id, s.name])], f.source)}
 ${optionsFor("angleFilter", "未创作角度", [["", "全部角度"], "多个角度", "已手选", "需重选"], f.angle)}
 ${optionsFor("signal", "证据", [["", "全部证据"], "有原始出处", "有互动", "型号对读", "中英对照", "双语待核", "多条记录", "多方报道", "仅线索"], f.evidence)}
 ${optionsFor(
   "duration",
   "日期",
   [
     [0, "所有日期"],
     [1, "今天"],
     [7, "近 7 天"],
     [30, "近 30 天"],
     [90, "近 90 天"],
     ...([0, 1, 7, 30, 90].includes(f.days) ? [] : [[f.days, "近 " + f.days + " 天"]]),
   ],
   f.days,
 )}
 ${optionsFor(
   "radarOrder",
   "排序",
   [
     ["时间", "按资料时间"],
     ["评分", "按选题评分"],
     ["入库", "按入库时间"],
   ],
   f.order,
 )}</div></div>`;
}
function radarPage() {
  return (
    sourceSummary() +
    (radarTab === "事件" ? panel("", filterTools()) + `<div id="results">${radarRows()}</div>` : sourceManager())
  );
}
function languagePair(r, summary = false) {
  const pair = r.parallel || r.parallel_warning;
  if (!pair) return "";
  const label = pair.warning ? tag("双语待核", "orange") : tag("中英对照", "blue");
  return (
    `<div class="languagePair"><div class="sub">${label}${r.notice ? link(r.notice.title, r.notice.url) : ""}${link(pair.title, pair.url)}</div>` +
    (pair.warning ? sub(pair.warning) : "") +
    (!summary ? sub(pair.criteria + " · " + pair.anchors.join("、") + "。属于同源材料，未逐句核译。") : "") +
    "</div>"
  );
}
function radarRows() {
  const d = radarData;
  if (!d) return panel("", blank("正在读取事件…"));
  const pager = () =>
    `<div class="actions">${d.page > 1 ? btn("上一页", "radarPage:" + (d.page - 1), "link") : ""}<small>${d.page} / ${d.pages}</small>${d.page < d.pages ? btn("下一页", "radarPage:" + (d.page + 1), "link") : ""}</div>`;
  const body = d.items
    .map((e) => {
      const count = e.coverage?.observations || 1;
      const score = btn(e.score + " 分", "topic:" + e.topic, "scoreBtn");
      const attrs = [
        e.attribution,
        e.listed ? "索引标注 " + e.listed : null,
        e.time_label ? e.time_label + " " + longDate(e.time) : "发布时间未标注",
      ].filter(Boolean);
      return `<article class="item radaritem"><div class="spread"><div class="grow"><div class="sub">${tag(e.category, "blue")}${tag(e.tags[0], "green")}<span>${esc(e.source)}</span>${count > 1 ? tag(count + " 条出处", "purple") : ""}${e.model_peers?.length ? tag("可对读型号", "purple") : ""}${e.stage === "已创作" ? tag("已创作") : e.angle_expired ? tag("需重选角度", "orange") : e.angle_choice ? tag("已手选", "green") : e.angle_count > 1 ? tag(e.angle_count + " 个角度", "blue") : ""}</div>
   ${btn(e.title, "topic:" + e.topic, "title")}</div>${score}</div>
   ${e.title_zh ? sub("索引译名 · " + e.title_zh) : ""}
   ${languagePair(e, true)}
   ${e.summary !== e.title ? sub(e.summary.slice(0, 200) + (e.summary.length > 200 ? "…" : "")) : ""}
   <div class="sub">${esc(attrs.join(" · "))}${e.origin ? link("来源", e.origin) : ""}${e.attention !== "数据不足" ? tag(e.attention.split(" · ")[0], "orange") : ""}</div></article>`;
    })
    .join("");
  return panel(
    "检索到 " + d.total + " 个事件",
    body ? body + `<div class="endnav">${pager()}</div>` : blank("没有匹配事件，可尝试缩短关键词或重置筛选"),
    pager(),
    "radar",
  );
}
async function loadRadar() {
  const request = ++radarRequest,
    params = new URLSearchParams(radarFilter);
  const result = await api("radar?" + params.toString());
  if (request !== radarRequest || page !== 1) return;
  radarData = result;
  radarFilter.page = result.page;
  if ($("#results")) $("#results").innerHTML = radarRows();
}
function sourceManager() {
  const h = S.source_health;
  const overview = `<div class="metrics">${[
    ["主地址有数据", h.direct],
    ["备用有数据", h.fallback],
    ["无匹配", h.empty],
    ["失败 / 限流", h.failed],
  ]
    .map(([k, v]) => `<div><strong>${v}</strong><small>${k}</small></div>`)
    .join("")}</div>`;
  return panel(
    "当前订阅",
    overview +
      sub("同一机构的项目和登记渠道合并计数。新闻索引、周报和产品目录只作为线索。") +
      `<div class="actions sourcefilters"><input id="sourceQuery" aria-label="筛选来源" type="search" placeholder="搜索机构、域名、来源…" value="${esc(sourceQuery)}">${optionsFor("sourceStatus", "连接状态", sourceStates, sourceStatus)}${btn("添加订阅", "entry", "", "plus")}</div><div id="sourceList">${sourceRows()}</div>`,
    '<div class="actions">' +
      btn("原有订阅诊断", "initialAccess") +
      btn("查看计数依据", "coverage", "link") +
      "</div>",
    "radar",
  );
}
function sourceRows() {
  const q = sourceQuery.trim().toLowerCase();
  const selected = S.sources.filter((s) => {
    const ok = s.enabled && s.count > 0 && ["正常", "备用可用", "未变化"].includes(s.status);
    return (
      (!q || [s.name, s.owner, s.primary_host, s.category].join(" ").toLowerCase().includes(q)) &&
      (sourceStatus === "全部" ||
        (sourceStatus === "原有订阅" && s.initial) ||
        (sourceStatus === "有数据" && ok) ||
        (sourceStatus === "待处理" && s.enabled && !ok) ||
        (sourceStatus === "备用可用" && ok && s.check?.fallback) ||
        (sourceStatus === "已停用" && !s.enabled))
    );
  });
  return (
    sub(selected.length + " 个订阅") +
    (selected
      .map((s) => {
        const state = s.enabled ? s.status : "已停用";
        return `<div class="item srcrow"><div>${btn(s.name, "diagnose:" + s.id, "title")}<div class="sub">${esc(s.owner)} · ${esc(s.attribution)} · ${esc(s.primary_host)}${s.companions?.length ? tag("同机构渠道 " + s.companions.length, "blue") : ""}${s.leads ? tag("间接线索 " + s.leads, "purple") : ""}</div></div>
    <div>${tag(state, healthTone(state))} ${s.enabled && s.count ? esc(s.count) + " 条" : ""}
    ${sub((s.error || s.check?.host || "等待检测") + " · " + stamp(s.checked))}</div>
    <div class="actions">${btn("详情", "diagnose:" + s.id, "link")}${btn(s.enabled ? "停用" : "启用", "toggle:" + s.id, "link")}</div></div>`;
      })
      .join("") || blank("没有匹配来源"))
  );
}
function showCoverage() {
  const h = S.source_health;
  show(
    "发布主体与下载渠道",
    panel(
      "可归属发布主体 · " + h.publishers.length,
      sub(
        "合并同一机构的多个项目，排除二次聚合、索引、目录和自定义订阅。数量反映覆盖范围。每个事件仍需单独核对证据。",
      ) +
        `<div class="sub">${h.publishers.map((x) => tag(x, "green")).join("")}</div>` +
        sub("最近 30 天有明确发布日期的主体 " + h.recent_publishers.length + " 个。只标有更新时间的不计入。"),
    ) +
      panel("实际下载主机 · " + h.hosts.length, h.hosts.map((x) => row(esc(x))).join("")) +
      panel(
        "来源类别",
        Object.entries(h.categories)
          .map(([k, v]) => kv(k, v + " 个订阅"))
          .join(""),
      ),
  );
}
function sisterSources(s) {
  const others = (s.companions || []).map((id) => item("sources", id)).filter(Boolean);
  if (!others.length) return "";
  return panel(
    "同一机构的其他公开材料",
    sub("这些订阅有数据，内容范围与当前栏目可能不同。它们不计入当前订阅的可用性，也不构成独立佐证。") +
      others
        .map((other) =>
          row(
            btn(other.name, "diagnose:" + other.id, "title") +
              sub(other.attribution + " · " + other.count + " 条 · 最近检测 " + longDate(other.checked)),
            btn("查看事件", "fromSource:" + other.id, "link"),
          ),
        )
        .join(""),
  );
}
function showTarget(dst) {
  if (!dst?.target) return "";
  return `<div class="sub">${tag(dst.hint, dst.matches ? "blue" : "orange")}${esc(dst.host || "未知域名")}</div>`;
}
function leadDetails(v) {
  return row(
    link(v.title, v.url) +
      showTarget(v.destination) +
      sub(v.name + (v.label ? " · 标注为 " + v.label : "") + " · 采集 " + longDate(v.updated)) +
      (v.reported ? sub((v.time_label || "目录标注") + " " + longDate(v.reported)) : "") +
      sub((v.checked ? longDate(v.checked) + " 研究记录 · " : "") + v.result) +
      (v.via ? link("查看目录", v.via) : "") +
      (v.paper ? " · " + link("按编号查论文", v.paper) : ""),
    v.topic ? btn("查看事件", "topic:" + v.topic, "link") : "",
  );
}
async function showCheck(id) {
  const s = item("sources", id),
    [logs, leads] = await Promise.all([
      api("source/" + id + "/checks"),
      s.leads ? api("source/" + id + "/leads") : [],
    ]);
  const c = logs[0] || {};
  const attempts = (c.attempts || [])
    .map((a) =>
      row(
        esc(a.host) +
          sub((a.error === "proxy_denied" ? "代理拒绝连接" : a.error || "收到响应") + " · " + (a.ms ?? 0) + " ms"),
        tag(a.http || "未连接", a.error ? "pink" : "green"),
      ),
    )
    .join("");
  const actions = `<div class="actions">${s.enabled && s.kind !== "search" ? btn("单独复测", "recheck:" + id, "primary", "refresh") : ""}${btn("查看该源事件", "fromSource:" + id)}${btn(s.enabled ? "停用" : "启用", "toggle:" + id, "link")}</div>`;
  show(
    s.name + " · 连接详情",
    panel(
      "主地址",
      link(s.primary_host, s.url) +
        sub(s.owner + " · " + s.category + " · " + s.attribution) +
        (s.sample_bytes ? sub("只读取目录开头 " + s.sample_bytes / 1024 + " KiB，最多采集 12 条完整记录。") : "") +
        sub((s.error || s.status) + (c.retry_after ? " · 可重试时间 " + c.retry_after : "")) +
        actions,
      tag(s.status, healthTone(s.status)),
    ) +
      panel(
        "最近读取路径",
        attempts +
          `<div class="sub">${(c.samples || []).map((u, i) => link("样本 " + (i + 1), u)).join("")}</div>`,
        tag(c.route || "待检测"),
      ) +
      sisterSources(s) +
      (leads.length
        ? panel(
            "其他渠道收录的相关线索",
            sub(
              "历史共 " +
                s.leads +
                " 个链接，以下最多展示 10 条。域名只用于比较链接指向。作者、正文和发布时间仍需核对。",
            ) +
              '<div class="leadDetails">' +
              leads.map(leadDetails).join("") +
              "</div>",
          )
        : "") +
      panel(
        "检测记录",
        logs
          .map((l) =>
            row(
              esc(longDate(l.created) + " · " + l.state) + sub((l.reason || l.host) + " · " + l.ms + " ms"),
              esc(l.qualified + " 条 / 新增 " + l.added),
            ),
          )
          .join(""),
      ),
  );
}
function citationList(refs, note) {
  const lines = refs
    .map((r) => {
      const result = note?.evidence.find((e) => e.id === r.id);
      const time = r.published
        ? "发布 " + longDate(r.published)
        : r.time_label && r.time_hint
          ? r.time_label + " " + longDate(r.time_hint)
          : "发布时间未标注";
      const via = r.via ? link("读取依据", r.via) : "";
      const cited = (r.citations || []).map((u, i) => link("引文 " + (i + 1), u)).join("");
      return row(
        `<div class="sub">${tag(r.channel, r.original ? "green" : "blue")}${esc(r.name)} · ${esc(r.owner)}</div>` +
          link(r.title, r.url) +
          (r.scope ? sub("抽样范围 · " + r.scope) : "") +
          (r.byline ? sub("署名 · " + r.byline) : "") +
          (r.doi ? sub("DOI · " + r.doi) : "") +
          (r.listed_source ? sub("索引标注来源 · " + r.listed_source) : "") +
          showTarget(r.destination) +
          languagePair(r) +
          sub(r.excerpt) +
          sub(time + " · 采集 " + longDate(r.created)) +
          (r.project_field
            ? sub("项目所属领域 · " + r.project_field + "。按登记项目补充分类，选题仍需核对具体材料。")
            : "") +
          sub("归并依据 · " + r.reason) +
          `<div class="sub">${via}${cited}</div>` +
          sub(result?.status || r.status),
      );
    })
    .join("");
  const extra = (note?.evidence || [])
    .filter((v) => !v.id && !v.alignment)
    .map((r) => row(link(r.name, r.url) + sub(r.status) + sub(r.excerpt)))
    .join("");
  const manifests = (note?.evidence || []).filter((r) => r.alignment);
  if (!manifests.length) return lines + extra;
  const versions = manifests
    .map((r) =>
      row(
        link(r.name, r.url) + sub(r.status) + sub("核对时间 " + longDate(r.checked)),
        tag(r.alignment, r.alignment === "一致" ? "green" : r.alignment === "版本不同" ? "blue" : "pink"),
      ),
    )
    .join("");
  return (
    lines +
    extra +
    `<section class="versionEvidence"><h3>下游版本对照</h3>
    ${sub("只核对项目和版本号。清单可能由项目方提交，打包时间可能不同。功能、性能和安全性仍需验证。")}
    ${versions}</section>`
  );
}
document.addEventListener("input", (event) => {
  if (event.target.id === "sourceQuery") {
    sourceQuery = event.target.value;
    $("#sourceList").innerHTML = sourceRows();
  }
});
document.addEventListener("change", (event) => {
  if (event.target.id === "sourceStatus") {
    sourceStatus = event.target.value;
    $("#sourceList").innerHTML = sourceRows();
  }
  if (event.target.closest("#radarFilters") && event.target.matches("select"))
    action("search").catch((e) => toast(e.message));
});

// A different project's release notes support only an observed mention of the same model.
function comparisonPanel(records = [], peers = [], stale = false) {
  if (!records?.length && !peers?.length) return "";
  const warning = "核对型号是否出现在各自项目的材料里。不能据此推断两边兼容、功能相同或性能达标。";
  const hints = (peers || [])
    .filter((p) => !records.some((r) => r.other.id === p.reference))
    .map((p) =>
      row(
        "<b>" + esc(p.name) + "</b>" + sub("摘要中也提到 " + Object.values(p.models).join("、")),
        tag("待回读", "orange"),
      ),
    )
    .join("");
  function side(item) {
    const at = item.term ? item.excerpt.indexOf(item.term) : -1;
    const quote =
      at < 0
        ? ""
        : esc(item.excerpt.slice(0, at)) +
          "<mark>" +
          esc(item.term) +
          "</mark>" +
          esc(item.excerpt.slice(at + item.term.length));
    return `<div>${link(item.name, item.url)}${sub(item.owner + " · " + item.label + " " + longDate(item.date))}${quote ? `<p class="angleQuote" dir="auto">${quote}</p>` : sub("没有可匹配的原句")}</div>`;
  }
  const matches = (records || [])
    .map(
      (r) => `<article class="item modelPair">
 <div class="spread"><strong>${esc(r.label)}</strong>${tag(r.matched ? "均有提及" : "需复查", r.matched ? "blue" : "orange")}</div>
 ${sub(r.reason + " · 回读 " + longDate(r.checked))}<div class="comparisonCols">${side(r.lead)}${side(r.other)}</div></article>`,
    )
    .join("");
  return panel(
    "型号对读",
    `<div class="modelMentions">${sub(warning)}
 ${stale ? sub("以下为已有研究记录，材料有变化，请重新研究。") : ""}
 ${matches}${hints ? sub("点击上方「研究原文」核对候选项目。") + hints : ""}</div>`,
  );
}
