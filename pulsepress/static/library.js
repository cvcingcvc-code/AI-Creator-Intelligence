/* History uses the whole database and a separate, explicitly built semantic index. */
const archiveDefaults = () => ({ q: "", platform: "全部", state: "全部", days: 0, page: 1 });
let libraryQuery = archiveDefaults(),
  libraryResults = null,
  indexSummary = null,
  libraryRequest = 0,
  glossaryHints = true;
function resetLibrary() {
  libraryQuery = archiveDefaults();
  libraryResults = indexSummary = null;
  libraryRequest++;
  glossaryHints = true;
}
function indexPanel(v) {
  if (!v) return sub("正在读取索引状态…");
  if (!v.configured)
    return row(
      "全文搜索可用" + sub("检索标题、正文、摘要、知识点和标签。可选用本机向量服务查找意思相近的稿件。"),
      btn("设置向量模型", "model:EMBED", "link"),
    );
  const job = v.job;
  const active = job && inProgress(job);
  const progress = active
    ? btn("取消索引", "cancel:" + job.id)
    : v.ready && v.batch
      ? btn("建立索引 · " + v.batch + " 篇", "indexBatch", "primary")
      : "";
  return `<div class="progressText">
     <div class="spread"><b>语义索引　${v.indexed} / ${v.total} 篇</b>${tag(v.local ? "本机" : "外部服务", v.local ? "green" : "orange")}</div>
     <div class="bar"><i style="width:${(100 * v.indexed) / Math.max(v.total, 1)}%"></i></div>
     ${sub(v.model + " · " + (v.ready ? (v.missing ? "待补齐 " + v.missing + " 篇" : "已覆盖全部当前稿件") : v.blocked))}
     ${v.ready && v.batch ? sub("本批最多 " + v.batch + " 次请求，预计预留 " + v.tokens + " Token" + (v.local ? "，费用为零" : "，约 $" + v.estimate.toFixed(6)) + "。今日剩余 " + v.remaining + " Token。") : ""}
     ${v.ready && v.preview.length && !active ? `<details class="modelExcerpts"><summary>查看本批将发送的具体文字</summary>${v.preview.map((entry) => `<h4>#${entry.article} · ${esc(entry.platform)} · v${entry.rev}</h4><p>${esc(entry.content)}</p>`).join("")}</details>` : ""}
     ${job ? sub("#" + job.id + " · " + job.status + "　" + (job.error || job.log.at(-1) || "")) : ""}
     <div class="actions">${progress}${btn("刷新索引", "indexRefresh", "link", "refresh")}${btn("模型设置", "model:EMBED", "link")}</div>
     </div>`;
}
function libraryControls() {
  const f = libraryQuery;
  const opts = (name, list, active) =>
    `<select id="${name}">${list.map(([v, t]) => `<option value="${esc(v)}" ${v === active ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
  return `<div class="historyFilters">
   <div class="actions"><input id="query" aria-label="检索历史内容" class="grow" maxlength="200" placeholder="搜索标题、正文或知识点" value="${esc(f.q)}">${btn("搜索", "search", "primary", "search")}${btn("语义检索", "semantic")}${indexSummary?.configured ? `<label class="glossaryOption"><input id="glossaryHints" type="checkbox" ${glossaryHints ? "checked" : ""}>结合知识点关联词</label>` : ""}</div>
   <div class="criteria">
    <label><span>平台</span>${opts(
      "historyPlatform",
      [
        ["全部", "全部平台"],
        ["微信", "微信公众号"],
        ["小红书", "小红书"],
      ],
      f.platform,
    )}</label>
    <label><span>状态</span>${select("historyState", ["全部", "未发布", "待审核", "已确认", "待手动发布", "已发布"], f.state)}</label>
    <label><span>创建日期</span>${opts(
      "historyDays",
      [
        [0, "全部日期"],
        [1, "今天"],
        [7, "近 7 天"],
        [30, "近 30 天"],
        [90, "近 90 天"],
        [365, "近一年"],
      ],
      f.days,
    )}</label>
    ${btn("重置", "libraryReset", "link")}
   </div>
   <div class="actions sampleQueries">${btn("之前讲过 MoE 吗？", "libraryExample:0", "link")}${btn("过去 30 天的具身智能热点", "libraryExample:1", "link")}${btn("适合小白的技术", "libraryExample:2", "link")}</div>
  </div>`;
}
function historyResults(data) {
  if (!data) return sub("正在读取历史稿件…");
  const q = data.terms;
  const expanded = q.variants.length > 1 ? "含近义词 · " + q.variants.join("、") : "";
  const line = [
    q.platform === "全部" ? "" : q.platform,
    q.state === "全部" ? "" : q.state,
    q.days ? "近 " + q.days + " 天" : "",
    expanded,
  ]
    .filter(Boolean)
    .join("　");
  const message = data.message ? sub(data.message) : "";
  const meta = data.semantic
    ? sub(
        "仅比较已建索引的稿件。余弦相似度表示文本接近程度，可能返回不相关的结果。" +
          (data.enrich ? "结合知识点关联词排序，显示原始相似度和额外排序分。" : "按原始相似度排序。"),
      )
    : sub(line);
  const rows =
    data.matches
      .map((a) => {
        const cover = a.cover
          ? `<img class="artthumb" loading="lazy" src="/api/image/${a.cover}.png" alt="">`
          : "";
        const fields =
          tag(a.platform === "微信" ? "微信公众号" : "小红书", a.platform === "微信" ? "green" : "pink") +
          tag(a.concept || "未分类") +
          " " +
          esc(a.state) +
          " · v" +
          a.rev +
          " · " +
          stamp(a.updated);
        const why = data.semantic
          ? tag("相似度 " + a.similarity.toFixed(3), "blue") +
            (a.cue ? tag("关联词「" + a.cue + "」+" + a.bonus, "green") : "")
          : a.match
            ? tag(a.match, "blue")
            : "";
        return `<article class="row item libraryItem">${cover}<div class="grow">${btn(a.title, "edit:" + a.id, "title")}<div class="sub">${fields}${why}</div>${sub(a.snippet)}</div>${btn("打开", "edit:" + a.id, "link")}</article>`;
      })
      .join("") || blank(q.q ? "没有匹配的稿件，试试缩短检索词或扩大日期范围。" : "还没有符合这些条件的稿件。");
  const paging =
    data.pages > 1
      ? `<div class="actions bookPages">${data.page > 1 ? btn("上一页", "bookPage:" + (data.page - 1)) : ""}${tag(data.page + " / " + data.pages)}${data.page < data.pages ? btn("下一页", "bookPage:" + (data.page + 1)) : ""}</div>`
      : "";
  return panel(
    data.semantic ? "语义检索" : "历史内容",
    message + meta + rows + paging,
    tag(data.total + " 篇", "blue"),
  );
}
function libraryView() {
  return (
    panel("", libraryControls()) +
    `<section id="indexPanel" class="panel">${indexPanel(indexSummary)}</section><div id="historyResults">${historyResults(libraryResults)}</div>`
  );
}
function readLibrary() {
  return {
    q: $("#query").value.trim(),
    platform: $("#historyPlatform").value,
    state: $("#historyState").value,
    days: +$("#historyDays").value,
    page: 1,
  };
}
async function refreshIndex() {
  const data = await api("semantic/status");
  if (page !== 10) return;
  indexSummary = data;
  if ($("#indexPanel")) $("#indexPanel").innerHTML = indexPanel(data);
}
async function fetchLibrary() {
  const sequence = ++libraryRequest;
  const [data, status] = await Promise.all([
    api("library?" + new URLSearchParams(libraryQuery)),
    api("semantic/status"),
  ]);
  if (sequence !== libraryRequest || page !== 10) return;
  libraryResults = data;
  indexSummary = status;
}
async function loadLibrary(filter) {
  libraryQuery = filter;
  await fetchLibrary();
  if (page === 10) render();
}
async function startIndex() {
  const status = indexSummary;
  if (!status?.ready || !status.batch) return;
  const dest = status.local ? "本机模型" : `外部服务 ${status.host}`;
  const price = status.local
    ? "费用为零。"
    : `此操作会产生费用，按配置预估本批最多 $${status.estimate.toFixed(6)}。`;
  if (
    !confirm(
      `为最近 ${status.batch} 篇未索引的稿件建立索引？\n将把篇名、备选标题、知识点、原理、摘要、关联词和标签的节选发给${dest}（${status.model}）。包含未发布稿件。\n${price}已完成的稿件会跳过。`,
    )
  )
    return;
  const job = await api("semantic/index", { ticket: status.ticket, allow_remote: !status.local });
  toast(job.message);
  await refreshIndex();
  S = await api("state?compact=true");
  if (S.agent_runs.some(inProgress)) watch();
  else if (page === 10) await refreshIndex();
}
async function semanticSearch() {
  const { page: ignored, ...criteria } = readLibrary(),
    status = indexSummary;
  if (!criteria.q) return toast("请输入想检索的内容");
  glossaryHints = $("#glossaryHints")?.checked ?? true;
  const external = status?.ready && status.indexed > 0 && !status.local;
  if (external && !confirm(`将检索词发给 ${status.host} 的 ${status.model}，最多一次付费请求。是否继续？`)) return;
  const request_id = Array.from(crypto.getRandomValues(new Uint32Array(4)), (v) =>
    v.toString(16).padStart(8, "0"),
  ).join("-");
  const id = ++libraryRequest;
  const result = await api("semantic", {
    ...criteria,
    enrich: glossaryHints,
    target: status?.target || "",
    allow_remote: !!external,
    request_id,
  });
  if (id !== libraryRequest || page !== 10) return;
  libraryResults = result;
  libraryQuery = { ...criteria, page: 1 };
  $("#historyResults").innerHTML = historyResults(result);
  await refreshIndex();
  if (!result.semantic) toast(result.message);
}
async function libraryExample(choice) {
  const text = ["之前有没有讲过MoE？", "过去30天有哪些具身智能热点？", "最近有哪些AI技术适合给小白讲？"][choice];
  $("#query").value = text;
  await action("search");
}
