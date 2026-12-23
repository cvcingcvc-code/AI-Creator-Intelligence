"use strict";
const $ = (q) => document.querySelector(q),
  $$ = (q) => [...document.querySelectorAll(q)];
const modal = $("#modal"),
  main = $("#main"),
  side = $("#side"),
  topbar = $("#top");
const paths = {
  dashboard: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  radar: "M21 12a9 9 0 1 1-9-9 M17 12a5 5 0 1 1-5-5 M12 12l8-8 M11 12a1 1 0 1 0 2 0a1 1 0 1 0-2 0",
  chart: "M3 20h18 M5 16v-5 M12 16V4 M19 16V8",
  bulb: "M9 17v-1c0-2-4-3-4-7a7 7 0 0 1 14 0c0 4-4 5-4 7v1z M10 21h4",
  book: "M12 6Q7 3 2 5v15q5-2 10 1 5-3 10-1V5q-5-2-10 1v15",
  chat: "M18 12a8 7 0 1 0-11 4l-3 3 5-1 M22 15a6 5 0 1 0-3 4l3 2-1-4Z M7 9h.3 M12 9h.3",
  cards: "M8 6h13v15H8z M16 3H3v13 M11 11h7 M11 15h4",
  image: "M3 4h18v16H3z M3 17l6-6 5 5 3-3 4 4 M14 9a1.5 1.5 0 1 0 3 0 1.5 1.5 0 1 0-3 0",
  review: "M8 5H4v16h16V5h-4 M8 3h8v4H8z M8 13l3 3 5-5",
  send: "M3 10 21 3l-7 18-3-8z M11 13 21 3",
  library: "M4 4v16 M9 4v16 M14 5l6 14",
  trend: "M3 17l6-6 4 4 8-9 M14 6h7v7",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l4 2",
  settings: "M4 6h9m4 0h3M4 12h3m4 0h9M4 18h8m4 0h4 M13 4h4v4h-4z M7 10h4v4H7z M12 16h4v4h-4z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
  play: "M6 4v16l14-8Z",
  menu: "M3 5h18M3 12h18M3 19h18",
  moon: "M20 15a9 9 0 0 1-11-11A9 9 0 1 0 20 15Z",
  refresh: "M20 5v5h-5 M4 19v-5h5 M20 10a8 8 0 0 0-15-2 M4 14a8 8 0 0 0 15 2",
  close: "M6 6l12 12M6 18 18 6",
  right: "M9 6l6 6-6 6",
  doc: "M5 3h10l4 4v14H5z M9 12h6M9 16h4M14 3v5h5",
  pie: "M10 3v11h11A9 9 0 1 1 10 3 M14 2v8h8a9 9 0 0 0-8-8Z",
  bolt: "M13 2 4 14h7l-1 8 10-13h-8Z",
  plus: "M5 12h14 M12 5v14",
  copy: "M9 9h12v12H9z M15 5V3H3v12h2",
};
const pages = [
  "今日工作台",
  "全球热点雷达",
  "行业舆情分析",
  "智能选题中心",
  "深度研究",
  "微信公众号",
  "小红书",
  "图片生成中心",
  "待审核草稿",
  "分发中心",
  "历史内容库",
  "数据复盘",
  "自动化任务",
  "模型与系统设置",
];
const names = Object.keys(paths),
  labels = ["时效性", "来源可信度", "真实关注度", "知识增量", "实用价值", "定位匹配", "视觉潜力", "差异化"];
const daily = ["分析", "研究", "创作", "图文审核", "整理", "复盘"];
const ic = (key, n = 18) =>
  key && paths[key]
    ? `<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`
    : "";
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (x) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[x],
  );
const btn = (text, action, cls = "", icon = "") =>
  `<button type="button" class="${cls}" data-do="${esc(action)}">${ic(icon)}${esc(text)}</button>`;
const tag = (s, color = "") => `<span class="tag ${color}">${esc(s)}</span>`;
const link = (name, href) => {
  try {
    const url = new URL(href);
    if (url.protocol === "https:" && !url.username && !url.password) {
      return '<a href="' + esc(url.href) + '" target="_blank" rel="noreferrer noopener">' + esc(name) + " ↗</a>";
    }
  } catch {
    /* Retain the label when an imported legacy reference has an invalid URL. */
  }
  return '<span class="muted">' + esc(name) + " · 请检查链接</span>";
};
const more = (idx, t = "查看全部") => btn(t + "  ›", "go:" + idx, "link");
const panel = (title, body = "", act = "", icon = "") =>
  `<section class="panel">${title ? `<div class="sectionhead"><h2>${ic(icon)}${esc(title)}</h2>${act}</div>` : ""}${body || blank()}</section>`;
const blank = (s = "暂无数据") => `<div class="blank">${esc(s)}</div>`;
const field = (name, id, value = "", type = "text") =>
  `<label><span>${esc(name)}</span>${type === "area" ? `<textarea id="${id}">${esc(value)}</textarea>` : `<input type="${type}" id="${id}" value="${esc(value)}">`}</label>`;
const select = (id, values, current) =>
  `<select id="${id}">${values.map((v) => `<option ${v === current ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>`;
const stamp = (s) => (s ? s.slice(5, 16).replace("T", " ") : "暂无");
const sub = (s) => `<p class="muted">${esc(s)}</p>`;
const row = (a, b = "") => `<div class="spread item"><div class="grow">${a}</div>${b}</div>`;
const kv = (k, v) => row(esc(k), `<b>${esc(v)}</b>`);
let S,
  page = 0,
  editing,
  activeVisual,
  toastTimer,
  watching = false,
  filter = "",
  localDraft;
if (localStorage.getItem("theme") === "dark") document.body.classList.add("dark");
async function api(path, data, binary = false) {
  const r = await fetch(
    "/api/" + path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Pulse": "1" },
          body: JSON.stringify(data),
        },
  );
  if (r.status === 403) throw Error("没有修改权限，请使用管理员账号");
  if (binary && r.ok) return r.blob();
  const json = await r.json().catch(() => ({ detail: "接口暂不可用，请重试" }));
  if (!r.ok) throw Error(typeof json.detail === "string" ? json.detail : json.detail?.[0]?.msg || "操作失败");
  return json;
}
function toast(s) {
  const t = $("#toast");
  (modal.open ? modal : document.body).appendChild(t);
  t.textContent = s;
  t.className = "visible";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = ""), 4200);
}
function closeModal() {
  document.body.appendChild($("#toast"));
  modal.close();
}
function show(title, content) {
  document.body.appendChild($("#toast"));
  modal.innerHTML = `<div class="spread"><h2>${esc(title)}</h2><button class="icon" aria-label="关闭" data-do="close">${ic("close")}</button></div><div class="sheet">${content}</div>`;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
const item = (key, id) => S[key].find((x) => x.id === +id);
const pending = () => S.articles.filter((a) => a.state === "待审核");
const today = (x) => x.created.slice(0, 10) === S.now.slice(0, 10);
const inProgress = (j) => ["排队中", "执行中"].includes(j.status);
const stat = (key, color, label, value, detail) =>
  `<div class="stat"><div class="spread"><div><div class="muted">${label}</div><strong>${value}</strong></div><div class="badge ${color}">${ic(key, 22)}</div></div><p><small>${esc(detail)}</small></p></div>`;
function topicRows(list) {
  return list
    .map((t, i) => {
      const e = item("events", t.event);
      if (!e) return "";
      return `<div class="row item"><span class="num">${String(i + 1).padStart(2, "0")}</span><div class="grow">${btn(t.angle, "topic:" + t.id, "title")}<div class="sub">${tag(e.tags[0], ["blue", "purple", "green", "orange"][i % 4])}${esc(e.analysis.source)}<span>·</span>${stamp(e.updated)}</div></div><div class="score">${t.score}<small> 分</small></div></div>`;
    })
    .join("");
}
function distribution() {
  const counts = S.intelligence.industries;
  let list = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  if (!list.length) return "";
  if (list.length > 6) list = [...list.slice(0, 5), ["其他", list.slice(5).reduce((n, v) => n + v[1], 0)]];
  const colors = ["#4566ed", "#23b9a2", "#9071ef", "#ffb34d", "#63bded", "#b6c4dd"];
  let n = 0;
  const stops = list.map(([, v], i) => `${colors[i]} ${n}% ${(n += (v / S.intelligence.total) * 100)}%`);
  return `<div class="ring" style="background:conic-gradient(${stops})"><div><b>${S.intelligence.total}</b><small>聚合事件</small></div></div><div class="legend">${list.map(([k, v], i) => `<label><i style="background:${colors[i]}"></i>${esc(k)}<b>${v}</b></label>`).join("")}</div>`;
}
function articles(list) {
  return list
    .map((a) => {
      const img = S.visual_assets.find((v) => v.article === a.id && v.position === 0);
      return `<div class="row item">${img ? `<img class="artthumb" loading="lazy" src="/api/image/${img.id}.png" alt="">` : ""}<div class="grow">${btn(a.title, "edit:" + a.id, "title")}<div class="sub">${tag(a.platform === "微信" ? "微信公众号" : "小红书", a.platform === "微信" ? "green" : "pink")}${esc(a.state)} · v${a.rev} · ${stamp(a.updated)}</div></div>${btn("打开", "edit:" + a.id, "link")}</div>`;
    })
    .join("");
}
function schedule() {
  const j = S.agent_runs[0],
    cfg = S.config;
  return (
    `<div class="timeline"><p>最近执行<small>　${stamp(j?.updated)}</small></p><p>下次运行<small>　${S.next}</small></p></div>` +
    row("自动化 " + tag(cfg.mode), btn(cfg.paused ? "恢复自动化" : "暂停自动化", "pause", "link")) +
    kv("模型用量", S.model_status.usage.tokens + " tokens") +
    kv("今日预估费用", "$" + S.model_status.usage.cost.toFixed(4)) +
    S.agent_runs
      .filter((j) => j.status === "失败")
      .slice(0, 2)
      .map((j) => sub(j.error))
      .join("")
  );
}
function dashboard() {
  const ok = S.source_health.available;
  const count = (key) => S.counts[key];
  return (
    `<div class="stats">${stat("radar", "blue", "今日采集", count("raw_items"), ok + " 个订阅 · " + S.source_health.publishers.length + " 个发布主体") + stat("bolt", "orange", "新增热点", count("events"), "高价值选题 " + S.ranked.filter((t) => t.score >= 75).length + " 个") + stat("doc", "green", "今日创作", count("articles"), "已生成 " + count("visual_assets") + " 张配图") + stat("review", "purple", "待审核稿件", pending().length, "已发布 " + S.publish_records.length + " 篇")}</div>` +
    `<div class="grid">${panel("高价值选题", topicRows(S.ranked.slice(0, 5)) || blank("点击「执行今日工作流」开始采集与研究"), more(3), "bulb")}${panel("行业分布", distribution(), more(2, "分析"), "pie")}</div>
 <div class="grid">${panel("待审核草稿", articles(pending().slice(0, 4)), more(8), "review")}${panel("自动化任务", schedule(), more(12, "管理"), "clock")}</div>` +
    panel("近 7 日新增事件", trend() + sub("值得关注的争议 · 暂无充分公众评论样本，未推算舆情比例"), "", "trend")
  );
}
function trend() {
  const days = Array.from({ length: 7 }, (_, i) =>
    new Date(Date.parse(S.now.slice(0, 10)) - (6 - i) * 86400000).toISOString().slice(0, 10),
  );
  const values = days.map((day) => S.intelligence.days[day] || 0);
  const peak = Math.max(1, ...values);
  return `<div class="weekBars" aria-label="近七天每日入库事件"><div class="gridLines"></div>${days.map((day, i) => `<div class="dayBar" title="${day} 入库 ${values[i]} 个事件"><b>${values[i]}</b><i style="height:${(values[i] * 100) / peak}%"></i><small>${day.slice(5)}</small></div>`).join("")}</div>`;
}
function schedulePanel() {
  const { checked, upcoming, recovery, sqlite } = S.scheduling;
  const runLog = recovery
    ? panel(
        "最近一次补跑或合并",
        sub(
          longDate(recovery.at) +
            " 检查，合并了 " +
            recovery.combined +
            " 个重叠时段。先补采，再执行错过的后续步骤。",
        ) +
          recovery.jobs
            .map((j) =>
              row(
                esc(j.kind) + sub("原定 " + longDate(j.planned)),
                tag((j.joined ? "沿用任务 " : "任务 ") + "#" + j.id, "blue"),
              ),
            )
            .join(""),
      )
    : "";
  return (
    panel(
      "运行状态",
      schedule() +
        (sqlite
          ? row("每日 " + esc(S.config.backup_time) + " · SQLite", btn("立即备份", "run:备份", "link"))
          : "") +
        sub(S.config.catch_up ? "当日补跑已开启" : "当日补跑已关闭"),
      more(13, "配置"),
    ) +
    panel(
      "接下来 · 北京时间",
      '<div id="scheduleCheck">' +
        sub(checked ? "最近检查 " + longDate(checked) : "等待调度器检查") +
        "</div>" +
        (upcoming
          .slice(0, 5)
          .map((j) => kv(stamp(j.at), j.kind))
          .join("") || sub("自动化已暂停或处于手动模式")),
    ) +
    runLog +
    panel(
      "手动补跑",
      daily.map((name, i) => row(S.config.times[i] + "　" + name, btn("补跑", "run:" + name, "link"))).join(""),
    )
  );
}
function jobsPanel() {
  return panel(
    "执行记录",
    S.agent_runs
      .map(
        (j) =>
          `<details data-job="${esc(j.id)}"><summary>#${esc(j.id)} ${esc(j.kind)}　${tag(j.status, j.status === "失败" ? "pink" : "blue")}　${stamp(j.created)}</summary>${j.log.map(sub).join("")}${j.error ? sub(j.error) : ""}${inProgress(j) ? btn("取消任务", "cancel:" + j.id) : btn("重新执行", "retry:" + j.id)}</details>`,
      )
      .join(""),
    btn("采集记录", "collections", "link") + btn("刷新", "refresh", "link", "refresh"),
  );
}
function settings() {
  const c = S.config;
  return `<div class="cols">${panel(
    "工作流设置",
    `<div class="form">
 <div class="actions">${select("mode", ["半自动", "手动", "持续"], c.mode)}${select("language", ["全部", "中文", "外文"], c.language)}${select("region", ["全球", "国内", "海外"], c.region)}</div>${field("采集间隔（分钟）", "interval", c.interval, "number")}${field("最低分", "minimum", c.minimum, "number")}
 ${S.scheduling.sqlite ? field("自动备份 · 北京时间", "backupTime", c.backup_time, "time") : ""}
 ${checkOption("catchUp", "服务恢复后补跑今天错过的任务", c.catch_up)}
 ${sub("只补当前计划。漏掉多轮采集时取最近一轮。首次启动和暂停期间的任务不补跑。暂停会停止定时队列，手动任务不受影响。")}<div class="cols">${c.times.map((t, i) => field(daily[i] + " · 北京时间", "time" + i, t, "time")).join("")}</div>${field("候选 / 研究 / 创作 / 公众号 / 小红书（逗号分隔）", "limits", c.limits.join(","))}${field("新稿默认水印", "watermark", c.watermark)}${field("评分权重 · " + labels.join(" / "), "weights", c.weights.join(","))}${btn("保存所有设置", "config", "primary")}</div>`,
  )}
 <div><div id="modelSection">${modelSection()}</div>${panel(
   "预算与写作偏好",
   `<div class="form">${sub("每日用量按北京时间统计。Token 上限为零时只用本地规则。")}${writingSelect(c)}${field("每日 Token 上限", "tokens", c.tokens, "number")}${field("每日美元预算", "budget", c.budget, "number")}${field("写作偏好", "prompt", c.prompt, "area")}${btn("保存所有设置", "config", "primary")}</div>`,
 )}
 ${stylePanel()}${panel("监测偏好", S.keywords.map((k) => btn(k.kind + " · " + k.word + " ×", "remove:" + k.id, "link")).join("") || sub("尚未添加关键词"), btn("新增", "entry", "link"))}
 ${panel("配置历史", S.setting_history.map((h) => row(stamp(h.created), btn("恢复", "rollback:" + h.id, "link"))).join(""))}</div></div>`;
}
function analytics() {
  return (
    panel("复盘建议", sub(S.report.message) + S.report.advice.map(sub).join("")) +
    panel(
      "真实运营记录",
      S.performance
        .map((m) => row(esc(item("articles", m.article)?.title) + sub(JSON.stringify(m.metrics))))
        .join("") || blank("暂无数据 · 在分发中心回填发布链接后可记录效果"),
    ) +
    panel("已发布作品", articles(S.articles.filter((a) => a.state === "已发布")))
  );
}
function view() {
  switch (page) {
    case 0:
      return dashboard();
    case 1:
      return radarPage();
    case 2:
      return (
        `<div class="cols">${panel("主要行业分布", distribution())}${panel("新增趋势", trend() + sub("仅统计入库事件。版本互动不能代表公众态度，暂无足够样本。"))}</div>` +
        activityPanel() +
        panel(
          "影响与风险 · 编辑推断",
          S.ranked
            .map((t) => {
              const a = item("events", t.event)?.analysis;
              return a ? row(btn(t.angle, "topic:" + t.id, "title") + sub(a.reasoning + " · " + a.attention)) : "";
            })
            .join(""),
        )
      );
    case 3:
      return (
        panel("优先候选", topicRows(S.ranked), "", "bulb") +
        panel("全部评分", topicRows(S.topics.slice().sort((a, b) => b.score - a.score)))
      );
    case 4:
      return panel(
        "研究笔记",
        S.research_notes
          .map((n) =>
            row(
              btn(item("topics", n.topic)?.angle || "查看笔记", "topic:" + n.topic, "title") +
                sub(n.evidence[0].name + " · " + n.evidence[0].status),
              tag(n.status, "orange"),
            ),
          )
          .join(""),
      );
    case 5:
    case 6:
      return panel(
        "全部稿件",
        articles(S.articles.filter((a) => a.platform === (page === 5 ? "微信" : "小红书"))),
      );
    case 7:
      return (
        S.articles
          .map((a) =>
            panel(
              a.title,
              gallery(S.visual_assets.filter((v) => v.article === a.id).sort((a, b) => a.position - b.position)),
              btn("打开稿件", "edit:" + a.id, "link"),
            ),
          )
          .join("") || blank()
      );
    case 8:
      return panel("等待人工确认", articles(pending()));
    case 9:
      return (
        panel(
          "传送记录",
          S.distribution_jobs
            .map((j) =>
              row("#" + j.article + " · " + esc(j.channel) + " · " + esc(j.status) + sub(j.error || j.updated)),
            )
            .join("") || sub("尚未分发"),
          S.wechat ? btn("检测微信权限", "wxcheck") : tag("微信未配置 · 手动模式"),
        ) +
        panel(
          "已确认与手动分发",
          articles(S.articles.filter((a) => a.state !== "待审核")) || blank("先到待审核草稿核验来源并确认内容"),
        )
      );
    case 10:
      return libraryView();
    case 11:
      return analytics();
    case 12:
      return `<div class="grid">${jobsPanel()}<div>${schedulePanel()}</div></div>`;
    case 13:
      return settings();
  }
}
function render() {
  // A pending settings response must not reset an in-progress style import,
  // especially its platform. Keep the file input itself and no persistent copy.
  const draft = page === 13 ? $("#styleImport") : null;
  const focused = draft?.contains(document.activeElement) ? document.activeElement : null;
  const expanded = $$("details[data-job][open]").map((el) => el.dataset.job);
  const groups = { 0: "工作空间", 5: "内容创作", 8: "审核与运营", 12: "系统" };
  side.innerHTML = `<div class="brand"><img src="/static/mark.svg" alt=""><div><b>PulsePress</b><small>北辰智能内容引擎</small></div></div><nav>${pages.map((name, i) => (groups[i] ? `<small>${groups[i]}</small>` : "") + `<button data-do="go:${i}" class="${i === page ? "active" : ""}">${ic(names[i])}${name}${i === 8 && pending().length ? `<span>${pending().length}</span>` : ""}</button>`).join("")}</nav><div class="identity"><div class="avatar">北</div><div><b>小北的AI实验室</b><br><small>个人工作空间</small></div></div>`;
  const busy = S.agent_runs.find(inProgress),
    paused = S.config.paused || S.config.mode === "手动";
  topbar.innerHTML = `<div class="flex"><button id="hamb" aria-label="导航" class="icon" data-do="menu">${ic("menu")}</button><span class="muted hide">工作空间</span><span class="hide">${ic("right", 14)}</span><b>${pages[page]}</b></div><div class="flex"><button class="link" data-do="go:12"><span class="dot" style="background:${paused ? "gray" : "var(--green)"}"></span>${busy ? busy.kind + "进行中" : paused ? "自动化暂停" : "系统运行中"}</button><span class="line"></span><button aria-label="检索历史" data-do="go:10" class="icon">${ic("search")}</button><button aria-label="切换主题" data-do="theme" class="icon">${ic("moon")}</button></div>`;
  const run = btn("执行今日工作流", "run:今日工作流", "primary", "play"),
    scan = btn("立即全网检索", "run:全网检索", "", "radar");
  const acts = [
    scan + run,
    btn("管理监测", "entry") + scan,
    btn("重新分析", "run:分析"),
    btn("批量研究", "run:研究", "primary"),
    btn("开始研究", "run:研究"),
    btn("生成公众号文章", "choose:微信", "primary"),
    btn("生成小红书笔记", "choose:小红书", "primary"),
    btn("一键生成全部配图", "run:配图", "primary"),
    btn("批量审核", "run:批量审核", "primary"),
    more(8, "审核草稿"),
    btn("未发布", "unpublished"),
    btn("生成复盘", "run:复盘"),
    run,
    "",
  ];
  const date = S.now.slice(0, 10).split("-"),
    week = "日一二三四五六"[new Date(S.now.slice(0, 10)).getUTCDay()];
  main.innerHTML =
    `<div class="head spread"><div><h1>${pages[page]}</h1>${sub(date[0] + " 年 " + Number(date[1]) + " 月 " + Number(date[2]) + " 日　星期" + week + "　·　北京时间")}</div><div class="actions">${acts[page]}</div></div>` +
    view();
  if (draft) {
    $("#styleImport")?.replaceWith(draft);
    focused?.focus({ preventScroll: true });
  }
  for (const el of $$("details[data-job]")) el.open = expanded.includes(el.dataset.job);
}
async function refresh() {
  S = await api("state?compact=true");
  if (page === 1 && radarTab === "事件") await loadRadar();
  if (page === 10) await fetchLibrary();
  if (page === 2) await loadActivity();
  render();
  if (S.agent_runs.some(inProgress)) watch();
}
async function watch() {
  if (watching) return;
  watching = true;
  try {
    while (S.agent_runs.some(inProgress)) {
      await new Promise((r) => setTimeout(r, 1400));
      S = await api("state?compact=true");
      if (page === 10 && !modal.open && indexSummary?.job && inProgress(indexSummary.job)) await refreshIndex();
      if (![1, 2, 10, 13].includes(page) && !modal.open) render();
    }
    if (page === 1 && !modal.open) {
      if (radarTab === "事件") await loadRadar();
      else render();
    }
    if (page === 10 && !modal.open) await refreshIndex();
    if (page === 2 && !modal.open) {
      const pendingQuery = $("#activitySearch")?.value;
      await loadActivity();
      if (page === 2) {
        render();
        if (pendingQuery !== undefined) $("#activitySearch").value = pendingQuery;
      }
    }
    const last = S.agent_runs[0];
    toast(last?.error || last?.kind + "已完成");
  } catch (e) {
    toast(e.message);
  } finally {
    watching = false;
  }
}
async function run(kind, topic, platform) {
  await api("run", { kind, topic, platform });
  closeModal();
  await refresh();
  toast(kind + "已加入队列");
}

async function topic(id) {
  const {
    topic: t,
    event: e,
    score,
    citations,
    change,
    activity,
    note,
    note_stale,
    card,
    angles,
    parent: former,
    related,
  } = await api("topic/" + id);
  show(
    "选题详情",
    panel(
      t.angle,
      sub(e.title) +
        (former ? btn("上次进展 · " + former.angle, "topic:" + former.id, "link") : "") +
        (related || [])
          .map((a) => row(btn("历史" + a.platform + "稿 · " + a.title, "edit:" + a.id, "link"), tag(a.state)))
          .join("") +
        `<div class="sub">${e.tags.map((x) => tag(x)).join("")}</div><br><div class="actions">${btn("研究原文", "research:" + id)}${angles?.expired && !angles.locked ? tag("请先重新选择角度", "orange") : btn("生成公众号文章", "write:" + id + ":微信", "primary") + btn("生成小红书笔记", "write:" + id + ":小红书", "primary")}</div>`,
      tag(t.score + " / 100"),
    ) +
      anglePanel(id, angles, citations[0]) +
      (activity?.length
        ? panel(
            "公开互动记录 · 近 30 天",
            activity.map((x) => activityLine(x, 30, true)).join("") +
              sub("仅反映这个版本或讨论串的累计计数。暂无足够样本判断公众态度。"),
          )
        : "") +
      (change ? panel("当前研究中的改动", sub(change.long) + releaseQuote(change)) : "") +
      comparisonPanel(note?.evidence[0]?.comparisons, e.analysis.model_peers, note_stale) +
      `<div class="cols topicDetails">${panel("评分依据", score.parts.map((p) => row(`<div class="spread"><b>${esc(p.label)}</b>${p.score} / ${p.max}</div><div class="bar"><i style="width:${(100 * p.score) / (p.max || 1)}%"></i></div>${sub(p.reason)}`)).join(""))}
 ${panel(
   "事件分析",
   Object.entries({
     来源陈述: e.title,
     证据状况: e.analysis.coverage?.status || "需复查旧记录",
     信息类型: e.analysis.attribution,
     企业与机构: e.analysis.owners?.join("、") || "缺少直接出处",
     技术切入点: e.analysis.technology,
     选题依据: e.analysis.selection?.basis || "原有选题，重新分析后可见",
     关注证据:
       e.analysis.attention === "数据不足" ? "数据不足 · 没有 7 天内可用于计分的公开读数" : e.analysis.attention,
     公众观点: e.analysis.sentiment,
     潜在风险: e.analysis.reasoning,
     创作建议: e.analysis.platform,
     ...(e.analysis.selection?.anchor && !e.analysis.selection.manual
       ? { "科普练习（编辑建议）": card.sample }
       : {
           下一步核查:
             e.analysis.category === "论文"
               ? "先核对作者研究的问题、样本来源和适用范围，再选择能说明问题的例子。"
               : "先找到与本次消息直接相关的技术细节，再设计使用场景。",
         }),
   })
     .map(([k, v]) => row(`<b>${k}</b>` + sub(v)))
     .join(""),
 )}</div>
 ${panel("来源与核验", citationList(citations, note))}` +
      (note
        ? panel(
            "研究结论 · " + (note_stale ? "材料已更新，请重新研究" : note.status),
            Object.entries(note.findings)
              .map(([k, v]) => row("<b>" + esc(k) + "</b>" + sub(v)))
              .join(""),
          )
        : sub("尚未研究")),
  );
}
const downloads = (aid, rev) =>
  `<a class="btn" href="/api/export/${aid}/html?rev=${rev}" download>导出 HTML</a><a class="btn" href="/api/export/${aid}/zip?rev=${rev}" download>下载图文 ZIP</a>`;
const copyBtns = (a) =>
  btn("复制标题", "copy:title", "link", "copy") +
  btn("复制正文", "copy:body", "link", "copy") +
  btn("复制标签", "copy:tags", "link", "copy") +
  (a.platform === "微信"
    ? btn("复制摘要", "copy:intro", "link", "copy") + btn("复制公众号排版", "copy:html", "link", "copy")
    : btn("复制首评", "copy:comment", "link", "copy"));
async function editor(id) {
  editing = await api("article/" + id);
  const a = editing.article,
    locked = a.state === "已发布",
    wx = a.platform === "微信";
  const refs = factLinks(editing);
  const buttons = locked
    ? btn("回填运营数据", "metrics")
    : btn("执行审核", "decide:审核") +
      (a.state === "待审核" ? btn("已核验来源", "decide:核验") : "") +
      (a.state === "待手动发布" ? "" : btn("退回", "decide:退回")) +
      (a.state === "待审核"
        ? btn("确认稿件", "decide:通过", "primary")
        : a.state === "已确认"
          ? btn("一键分发准备", "decide:准备", "primary")
          : btn("回填发布链接", "decide:已发布", "primary"));
  show(
    "#" + a.id + "　" + a.platform + " · " + a.state + " · v" + a.rev,
    panel(
      "",
      generationCard(editing) +
        factHeader(editing.facts) +
        `<div class="form">${field("标题", "title", a.title)}
 <details><summary>5 个备选标题</summary>${a.titles.map((t, i) => row(locked ? esc(t) : btn(t, "pick:" + i, "title"))).join("")}</details>
 ${field(wx ? "公众号摘要 · 微信草稿接口取前 100 字" : "笔记摘要 · 仅在内部使用", "intro", a.intro, "area")}
 <div id="draftMetrics" class="actions"></div>
 ${locked ? "" : editorTools()}
 ${field("Markdown 正文", "body", a.body, "area")}
 <div id="rewriteSlot"></div>
 <div class="cols">${field("标签", "tags", a.tags)}${field("首评建议", "comment", a.comment)}</div>
 <div class="actions">${locked ? "" : btn("保存到草稿箱", "save", "primary")}${btn("手机预览", "preview")}${downloads(id, a.rev)}</div>
 <div class="actions">${copyBtns(a)}</div>${sub("手机预览会显示当前输入。下载、复制公众号排版与审核使用已保存版本，保存修改后需要重新核验。")}</div>`,
    ) +
      panel("图文素材", picturePanel(editing)) +
      panel(
        "事实核对",
        refs + factRows(editing),
        tag("v" + a.rev + " · " + editing.facts.pending + " 项待核对", editing.facts.pending ? "orange" : "blue"),
      ) +
      panel(
        "审核结果",
        reviewCard(editing) +
          `<br><div class="actions">${buttons}${wx && S.wechat && a.state === "已确认" ? btn("存入微信草稿箱", "wxsend") : ""}</div>`,
      ) +
      (a.state === "待手动发布"
        ? panel(
            "手动发布清单",
            `<p>① 核对来源和配图　② 复制标题、正文和标签　③ 下载图片后在官方后台排版　④ 本人确认发布后回填链接</p><br>${link("打开官方后台", wx ? "https://mp.weixin.qq.com/" : "https://creator.xiaohongshu.com/")}`,
          )
        : "") +
      panel("版本历史", `<div id="versionList">${historyRows(editing)}</div>`),
  );
  initEditor();
  if (locked) $$("dialog input,dialog textarea").forEach((x) => (x.readOnly = true));
}
function getFields(keys) {
  return Object.fromEntries(keys.map((k) => [k, $("#" + k).value]));
}
const articleData = () => getFields(["title", "body", "tags", "comment", "intro"]);
const dirty = () =>
  modal.open && editing && $("#body") && Object.entries(articleData()).some(([k, v]) => v !== editing.article[k]);
async function changed(path, data, id) {
  const v = await api(path, data);
  closeModal();
  await refresh();
  if (id) await editor(id);
  toast(v.message || "已保存");
}
async function action(code) {
  const [key, x, y] = code.split(":"),
    a = editing?.article;
  if (
    (editorPending() || stylePending()) &&
    ["edit", "image", "version", "close", "sample", "preferences"].includes(key) &&
    !confirm("离开会丢失未保存修改，继续吗？")
  )
    return;
  if (markChanged() && ["decide", "wxsend", "save", "version", "factMark"].includes(key))
    return toast("请先更新或重置本稿水印");
  if (["decide", "wxsend"].includes(key) && dirty()) return toast("请先保存内容，再核验、审核或确认当前版本");
  if (proposalChanged() && ["decide", "wxsend", "save", "factMark"].includes(key))
    return toast("请先采用或放弃手动调整的改写建议");
  if (factFormOpen() && ["decide", "wxsend", "save", "version"].includes(key))
    return toast("请先记录或取消核对意见");
  switch (key) {
    case "facts":
      goFacts();
      break;
    case "factLocate":
      showClaim(x);
      break;
    case "factEdit":
      editFact(x);
      break;
    case "useRef":
      $("#factLink").value = editing.note.evidence[+x].url;
      break;
    case "factMark":
      await markFact(x, y);
      break;
    case "theme":
      document.body.classList.toggle("dark");
      localStorage.setItem("theme", document.body.classList.contains("dark") ? "dark" : "light");
      break;
    case "menu":
      document.body.classList.toggle("menu");
      break;
    case "activityPage":
      await loadActivity(currentActivity(+x));
      break;
    case "activityReset":
      await loadActivity(activityDefault());
      if (page === 2) render();
      break;
    case "measure":
      await measure(x, y);
      break;
    case "go":
      page = +x;
      activityFilter = activityDefault();
      board = null;
      activityRef++;
      resetLibrary();
      filter = "";
      radarFilter = radarDefault();
      radarTab = "事件";
      sourceQuery = "";
      sourceStatus = "全部";
      radarData = null;
      document.body.classList.remove("menu");
      closeModal();
      await refresh();
      window.scrollTo(0, 0);
      break;
    case "close":
      closeModal();
      break;
    case "refresh":
      await refresh();
      break;
    case "run":
      await run(x);
      break;
    case "coverage":
      showCoverage();
      break;
    case "initialAccess":
      await showInitialAccess();
      break;
    case "collections":
      await showCollections();
      break;
    case "collectionPage":
      await showCollections(+x, collectionScope);
      break;
    case "batch":
      await showBatch(+x);
      break;
    case "downloadBatch":
      downloadBatch();
      break;
    case "recheckGroup":
      await run(x);
      break;
    case "diagnose":
      await showCheck(x);
      break;
    case "recheck":
      await changed("source/" + x + "/check", {});
      break;
    case "sourceFilter":
      radarTab = "来源";
      sourceStatus = x;
      sourceQuery = "";
      render();
      break;
    case "radarTab":
      radarTab = x;
      radarData = null;
      render();
      if (x === "事件") await loadRadar();
      break;
    case "fromSource":
      closeModal();
      radarTab = "事件";
      radarFilter = { ...radarDefault(), source: +x };
      radarData = null;
      render();
      await loadRadar();
      break;
    case "radarReset":
      radarFilter = radarDefault();
      radarData = null;
      render();
      await loadRadar();
      break;
    case "radarPage":
      radarFilter.page = +x;
      await loadRadar();
      window.scrollTo(0, 0);
      break;
    case "research":
      await run("指定研究", +x);
      break;
    case "choose":
      show(
        "选择创作主题",
        panel(
          "优先候选",
          S.ranked.map((t) => row(esc(t.angle), btn("生成" + x, "write:" + t.id + ":" + x, "link"))).join(""),
        ),
      );
      break;
    case "write": {
      const old = S.articles.find((a) => a.topic === +x && a.platform === y);
      if (old) await editor(old.id);
      else await run("指定创作", +x, y);
      break;
    }
    case "cancel":
      await changed("cancel/" + x, {});
      break;
    case "model":
      modelDialog(x);
      break;
    case "modelHelp":
      modelHelp();
      break;
    case "modelSelect":
    case "modelProbe":
    case "modelExercise":
    case "modelTrial":
      await modelAction(key, x);
      break;
    case "retry": {
      const j = item("agent_runs", x);
      if (j.kind === "语义索引") {
        await action("go:10");
        toast("请检查待建索引数量后重新确认");
      } else if (j.kind === "来源复测") await changed("source/" + j.params.source + "/check", {});
      else await run(j.kind, j.params.topic, j.params.platform);
      break;
    }
    case "pause":
      await changed("config", { ...S.config, paused: !S.config.paused });
      break;
    case "config": {
      const data = {
        ...S.config,
        ...getFields([
          "mode",
          "language",
          "region",
          "interval",
          "minimum",
          "tokens",
          "budget",
          "writing_mode",
          "watermark",
          "prompt",
        ]),
      };
      for (const k of ["limits", "weights"])
        data[k] = $("#" + k)
          .value.split(/[,，]/)
          .map(Number);
      data.backup_time = $("#backupTime")?.value || S.config.backup_time;
      data.catch_up = $("#catchUp").checked;
      data.times = daily.map((_, i) => $("#time" + i).value);
      await changed("config", data);
      break;
    }
    case "rollback":
      await changed("config", item("setting_history", x).value);
      break;
    case "toggle":
      await changed("source/" + x, {});
      break;
    case "entry":
      show(
        "添加监测",
        panel(
          "",
          `<div class="form">${select("kind", ["关键词", "企业", "模型", "行业", "订阅源", "黑名单"])}${field("名称或词语", "word")}${field("订阅源填 HTTPS RSS 地址；行业填匹配词，以空格分隔", "value")}${btn("添加", "add", "primary")}</div>`,
        ),
      );
      break;
    case "add":
      await changed("entry", getFields(["kind", "word", "value"]));
      break;
    case "remove": {
      let k = item("keywords", x);
      await changed("entry", { word: k.word, kind: k.kind });
      break;
    }
    case "setAngle":
      await setAngle(+x, y);
      break;
    case "topic":
      await topic(+x);
      break;
    case "semantic":
      await semanticSearch();
      break;
    case "libraryReset":
      await loadLibrary(archiveDefaults());
      break;
    case "libraryExample":
      await libraryExample(+x);
      break;
    case "bookPage":
      await loadLibrary({ ...libraryQuery, page: +x });
      window.scrollTo(0, 0);
      break;
    case "indexBatch":
      await startIndex();
      break;
    case "indexRefresh":
      await refreshIndex();
      break;
    case "stylePage":
      await refreshSamples(+x);
      break;
    case "sample":
      await editSample(+x, y);
      break;
    case "saveSample":
    case "restoreSample":
      await saveSample(key === "restoreSample");
      break;
    case "preferences":
      await preferences(x, y);
      break;
    case "ruleSave":
    case "ruleRestore":
      await saveRules(key === "ruleRestore");
      break;
    case "stylePreview":
      await previewRules();
      break;
    case "useAccent":
      $("#prefAccent").value = x;
      $("#useAccent").checked = true;
      await previewRules();
      break;
    case "style":
      await importStyle();
      break;
    case "rich":
      rich();
      break;
    case "format":
      $("#rich").focus();
      document.execCommand(x === "bold" ? "bold" : "formatBlock", false, x);
      break;
    case "rewrite":
      await startRewrite();
      break;
    case "askLocal":
      await suggest(false);
      break;
    case "askModel":
      await suggest(true);
      break;
    case "acceptProposal":
      acceptProposal();
      break;
    case "discardProposal":
      closeProposal();
      break;
    case "undoEdit":
      undoProposal();
      break;
    case "backPreview":
      returnToEditor();
      break;
    case "compare":
      await compareVersion(+x);
      break;
    case "backCompare":
      backCompare();
      break;
    case "restore":
      await restoreVersion(+x, y);
      break;
    case "older":
      await olderHistory();
      break;
    case "saveMark":
      await saveMark();
      break;
    case "resetMark":
      $("#articleMark").value = editing.watermark;
      break;
    case "imagePreview":
      await previewPicture();
      break;
    case "move": {
      const from = editing.assets.findIndex((v) => v.id === +x);
      await moveCard(from, from + Number(y));
      break;
    }
    case "aiimage":
      if (pictureChanged()) return toast("请先保存图片的修改");
      if (confirm("将使用已配置的图片模型与预算生成插画，继续？"))
        await changed("background/" + activeVisual.id + "?rev=" + activeVisual.rev, {}, activeVisual.article);
      break;
    case "search":
      filter = $("#query").value;
      if (page === 10 && /适合.{0,5}(?:小白|新手|入门)|(?:小白|新手).{0,5}适合/.test(filter)) {
        page = 3;
        filter = "";
        render();
        window.scrollTo(0, 0);
        break;
      }
      if (page === 10 && /热点\s*[？?。]?\s*$/.test(filter)) {
        const request = filter.trim().normalize("NFKC");
        const period = request.match(/^(?:过去|最近|近)?\s*(\d{1,4})\s*天(?:内)?/);
        const days = Math.min(3650, Math.max(1, Number(period?.[1] || 30)));
        radarFilter = {
          ...radarDefault(),
          q: request
            .slice(period?.[0].length ?? 0)
            .replace(/^\s*(?:最近|近期)?\s*(?:有哪些|的)?\s*|\s*热点\s*[？?。]?\s*$/g, "")
            .trim()
            .replace(/的$/, ""),
          days,
        };
        radarTab = "事件";
        radarData = null;
        page = 1;
        await refresh();
        break;
      }
      if (page === 1) {
        radarFilter = {
          q: filter,
          industry: $("#industry").value,
          category: $("#category").value,
          source: +$("#origin").value,
          evidence: $("#signal").value,
          angle: $("#angleFilter").value,
          days: +$("#duration").value,
          order: $("#radarOrder").value,
          page: 1,
        };
        await loadRadar();
      } else {
        await loadLibrary(readLibrary());
      }
      break;
    case "unpublished":
      await loadLibrary({ ...archiveDefaults(), state: "未发布" });
      break;
    case "edit":
      await editor(+x);
      break;
    case "pick":
      $("#title").value = a.titles[+x];
      draftChanged();
      break;
    case "version": {
      if ($("#rich") && !$("#rich").hidden) rich();
      const old = editing.versions.find((v) => v.rev === +x).snapshot;
      for (const k of Object.keys(articleData())) $("#" + k).value = old[k];
      modal.scrollTop = 0;
      draftChanged();
      toast("已载入历史内容，保存后形成新版本");
      break;
    }
    case "save":
      await changed("article/" + a.id, { ...articleData(), rev: a.rev }, a.id);
      break;
    case "preview":
      await mobilePreview();
      break;
    case "copy":
      if (x === "html") return copyLayout(a);
      await navigator.clipboard.writeText($("#" + x).value);
      toast("已复制");
      break;
    case "image":
      await imageEditor(+x);
      break;
    case "redraw":
      if (imageData().sync_theme && !confirm("将配色应用到这篇稿件的全部图片？历史版本仍会保留。")) return;
      await changed("image/" + activeVisual.id, imageData(), activeVisual.article);
      break;
    case "decide": {
      if (["核验", "通过", "准备"].includes(x) && editing.facts.pending) {
        goFacts();
        return toast("还有 " + editing.facts.pending + " 项待核对，请记录意见或编辑正文");
      }
      if (x === "核验" && !confirm("已逐项核对原文、日期、适用范围、示例及图片，确认当前版本的事实依据？")) return;
      if (["通过", "准备"].includes(x) && !confirm("确认" + x + "当前版本？此操作不会公开发布。")) return;
      let text =
        x === "退回" ? prompt("填写退回原因") : x === "已发布" ? prompt("请粘贴已由你本人发布的作品链接") : "";
      if (text === null) return;
      await changed("decision/" + a.id, { rev: a.rev, action: x, text }, a.id);
      break;
    }
    case "wxcheck":
      await changed("wechat/check", {});
      break;
    case "wxsend":
      if (confirm("将上传素材并保存到真实公众号草稿箱，不会公开发布。继续？"))
        await changed("wechat/draft/" + a.id, { rev: a.rev, confirm: "仅保存微信草稿" }, a.id);
      break;
    case "metrics":
      show(
        "真实运营数据",
        panel(
          "",
          `<div class="form">${["阅读", "曝光", "点赞", "收藏", "评论", "分享", "新增关注", "人工评分"].map((v, i) => field(v, "m" + i, "", "number")).join("")}${btn("保存记录", "record", "primary")}</div>`,
        ),
      );
      break;
    case "record":
      await changed(
        "performance/" + a.id,
        Object.fromEntries(
          ["阅读", "曝光", "点赞", "收藏", "评论", "分享", "新增关注", "人工评分"]
            .map((k, i) => [k, $("#m" + i).value])
            .filter((v) => v[1] !== ""),
        ),
      );
      break;
  }
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-do]");
  if (!b) return;
  try {
    b.disabled = true;
    await action(b.dataset.do);
  } catch (err) {
    toast(err.message);
  } finally {
    b.disabled = false;
  }
});
document.addEventListener("keydown", (e) => {
  if (e.target.id === "query" && e.key === "Enter") action("search").catch((e) => toast(e.message));
  if (e.target.id === "activitySearch" && e.key === "Enter" && !e.isComposing)
    action("activityPage:1").catch((e) => toast(e.message));
});
modal.addEventListener("cancel", (e) => {
  e.preventDefault();
  action($("#livePreview") ? "backPreview" : $("#compareView") ? "backCompare" : "close");
});
modal.addEventListener("dragstart", (e) => {
  const id = e.target.closest("[data-asset]")?.dataset.asset;
  if (id) e.dataTransfer.setData("text/plain", id);
});
modal.addEventListener("dragover", (e) => {
  if (e.target.closest("[data-asset]")) e.preventDefault();
});
modal.addEventListener("drop", async (e) => {
  const dest = e.target.closest("[data-asset]");
  if (!dest || editing?.article.platform !== "小红书") return;
  e.preventDefault();
  const ids = editing.assets.map((v) => v.id);
  const from = ids.indexOf(+e.dataTransfer.getData("text/plain")),
    to = ids.indexOf(+dest.dataset.asset);
  await moveCard(from, to).catch((e) => toast(e.message));
});
let checkingSchedule = false;
async function checkSchedule() {
  const available = () => S && !watching && !modal.open && !document.hidden && (page === 0 || page === 12);
  if (checkingSchedule || !available()) return;
  checkingSchedule = true;
  try {
    const info = await api("schedule");
    if (!available()) return;
    const updated =
      info.head !== S.scheduling.head ||
      info.upcoming[0]?.at !== S.scheduling.upcoming[0]?.at ||
      info.upcoming[0]?.kind !== S.scheduling.upcoming[0]?.kind ||
      S.now.slice(0, 10) !== info.checked?.slice(0, 10);
    if (updated) {
      const data = await api("state?compact=true");
      if (!available()) return;
      S = data;
      render();
      if (S.agent_runs.some(inProgress)) watch();
    } else if ($("#scheduleCheck") && info.checked) {
      $("#scheduleCheck").innerHTML = sub("最近检查 " + longDate(info.checked));
    }
  } catch {
    if ($("#scheduleCheck")) $("#scheduleCheck").innerHTML = sub("未能连接服务，请检查启动窗口");
  } finally {
    checkingSchedule = false;
  }
}
document.addEventListener("visibilitychange", checkSchedule);
setInterval(checkSchedule, 20000);
refresh().catch((e) => toast(e.message));

function toMarkdown(node) {
  if (node.nodeType === 3) return node.nodeValue;
  const text = [...node.childNodes].map(toMarkdown).join("");
  switch (node.nodeName) {
    case "B":
    case "STRONG":
      return "**" + text + "**";
    case "H2":
      return "## " + text + "\n\n";
    case "BLOCKQUOTE":
      return "> " + text.trim() + "\n\n";
    case "BR":
      return "\n";
    case "DIV":
    case "P":
      return text + "\n\n";
    default:
      return text;
  }
}
function rich() {
  const body = $("#body"),
    area = $("#rich"),
    toggle = area.hidden;
  if (toggle) {
    area.innerHTML = body.value
      .split(/\n\n+/)
      .map((s) => {
        let t = s.startsWith("## ") ? "h2" : s.startsWith("> ") ? "blockquote" : "p";
        return `<${t}>${esc(s.replace(/^(## |> )/, ""))
          .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
          .replaceAll("\n", "<br>")}</${t}>`;
      })
      .join("");
    area.oninput = () => {
      body.value = toMarkdown(area).trim();
      draftChanged();
    };
    area.onpaste = (e) => {
      e.preventDefault();
      document.execCommand("insertText", false, e.clipboardData.getData("text/plain"));
    };
    area.ondrop = (e) => e.preventDefault();
  }
  area.hidden = !toggle;
  $("#toolbar").hidden = !toggle;
  body.closest("label").hidden = toggle;
}
