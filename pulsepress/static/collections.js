/* One immutable comparison per collection. Partial checks never replace the full-run baseline. */
let collectionPage = 1,
  collectionScope = "全部",
  batchData,
  collectionRequest = 0;
const collectionScopes = ["全部", "全量采集", "原有订阅复测", "临时失败补采", "单源复测"];
const collectionLabel = (run) => "#" + run.id + " · " + run.scope + " · " + longDate(run.finished);
function progressBar(t) {
  const ratio = (100 * t.available) / Math.max(1, t.total);
  return `<div class="sourceRatio"><div class="bar"><i style="width:${ratio}%"></i></div><strong>${t.available} / ${t.total}</strong></div>`;
}
async function showCollections(page = 1, scope = "全部") {
  const request = ++collectionRequest;
  const data = await api("collections?" + new URLSearchParams({ page, scope }));
  if (request !== collectionRequest) return;
  collectionScope = scope;
  collectionPage = data.page;
  const toolbar = `<div class="actions">${data.initial ? btn("复测原有 " + data.initial + " 个订阅", "recheckGroup:原有订阅复测", "", "refresh") : ""}
      ${data.temporary ? btn("补采 " + data.temporary + " 个临时失败", "recheckGroup:临时失败补采", "primary") : ""}${btn("刷新记录", "collectionPage:" + data.page, "link")}</div>`;
  const lines = data.items
    .map((r) => {
      const t = r.summary;
      const problem = Object.entries(t.problems)
        .map(([k, v]) => k + " " + v)
        .join(" · ");
      return `<article class="collectionRow item">
     <div>${btn(collectionLabel(r), "batch:" + r.id, "title")}
       ${sub("新增 " + t.added + " 条 · " + t.publishers + " 个发布主体 · " + t.hosts + " 个下载主机" + (r.job ? " · 任务 #" + r.job : ""))}
       ${problem ? sub(problem) : ""}</div>
     <div>${progressBar(t)}${sub("主地址 " + t.direct + " · 备用 " + t.backup + " · 失败 " + t.failed)}</div>
     ${btn("查看详情", "batch:" + r.id, "link")}
     </article>`;
    })
    .join("");
  const paging = `<div class="actions bookPages">${data.page > 1 ? btn("上一页", "collectionPage:" + (data.page - 1), "link") : ""}
    ${tag(data.page + " / " + data.pages + " · " + data.total + " 批")}
    ${data.page < data.pages ? btn("下一页", "collectionPage:" + (data.page + 1), "link") : ""}</div>`;
  show(
    "采集记录",
    panel(
      "按范围复测",
      sub(
        "临时补采只覆盖当前仍失败的公开订阅，跳过权限、代理拒绝、限流和付费搜索。更改云端网络后，可单独复测最初的订阅。",
      ) +
        toolbar +
        btn("原有订阅诊断", "initialAccess", "link"),
    ) +
      panel(
        "历史批次",
        sub(
          "按本批实际参与的订阅统计，未变化的缓存也计入可用。单源和小组复测分别记录。旧批次只保留实际可查的结束时间。",
        ) +
          `<div id="collectionRows">${lines || blank("还没有采集记录。执行全网检索或复测后可以在这里查看。")}</div>` +
          paging,
        optionsFor("collectionScope", "检测范围", collectionScopes, scope),
      ),
  );
  $("#collectionScope").onchange = (e) => showCollections(1, e.target.value).catch((err) => toast(err.message));
}
function changeTone(change) {
  if (["转为失败", "转为无匹配", "切到备用", "原因变化"].includes(change)) return "orange";
  if (["恢复可用", "主地址恢复"].includes(change)) return "green";
  return "blue";
}
function batchRows() {
  const q = $("#batchSearch").value.toLowerCase().trim(),
    f = $("#batchStatus").value;
  const items = batchData.items.filter((r) => {
    if (
      q &&
      ![r.name, r.owner, r.primary_host, r.host, r.reason, r.label].some((t) =>
        String(t || "")
          .toLowerCase()
          .includes(q),
      )
    )
      return false;
    if (f === "原有订阅") return r.original;
    if (f === "触发重试") return r.retried;
    if (f === "有变化") return !["无变化", "首次对照"].includes(r.change);
    return f === "全部" || r.outcome === f;
  });
  $("#batchRows").innerHTML =
    sub(items.length + " 个订阅") +
    items
      .map((r) => {
        const log = r.attempts
          .map(
            (x) =>
              `<li>${esc(x.host)} · ${esc(x.http || "未连接")} · ${x.ms ?? 0} ms ${esc(x.error || "")} ${x.retry ? " · 将重试一次" : ""}${x.sampled ? " · 抽样读取 " + Math.ceil(x.bytes / 1024) + " KiB" : ""}</li>`,
          )
          .join("");
        return `<details class="batchSource item"><summary><span>${esc(r.name)}</span><span class="badges">
       ${batchData.previous && r.change !== "无变化" ? tag(r.change, changeTone(r.change)) : ""}
       ${tag(r.outcome, healthTone(r.state))}${r.qualified ? " " + r.qualified + " 条" : ""}</span></summary>
       ${sub(r.owner + " · " + r.attribution + " · 主机 " + r.primary_host + " · " + r.ms + " ms")}
       ${sub((r.before ? "此前 " + r.before + " · " : "") + r.state + " · 本批新增 " + r.added + " 条 · 重复 " + r.repeated + " 条")}
       ${r.reason ? sub(r.reason) : ""}${r.until ? sub("下次允许重试时间 " + r.until) : ""}
       ${r.newest ? sub("最新明确发布日期 " + longDate(r.newest)) : ""}
       ${log ? `<ol class="batchAttempts">${log}</ol>` : sub("未记录出站请求")}
       ${btn("查看最新来源详情", "diagnose:" + r.source, "link")}</details>`;
      })
      .join("") +
    (!items.length ? blank("没有符合条件的来源") : "");
}
async function showBatch(id) {
  const request = ++collectionRequest;
  const batch = await api("collections/" + id);
  if (request !== collectionRequest) return;
  batchData = batch;
  const { current: r, previous: prev } = batch,
    t = r.summary;
  const header = `<div class="actions">${btn("返回批次列表", "collectionPage:" + collectionPage, "link")}${prev ? btn("查看对照批次", "batch:" + prev.id, "link") : ""}${btn("下载本批 JSON", "downloadBatch", "", "doc")}</div>`;
  const totals =
    `<div class="insightStats">
    ${[
      ["可用订阅", t.available + " / " + t.total],
      ["新增情报", t.added + " 条"],
      ["发布主体", t.publishers + " 个"],
      ["失败", t.failed + " 个"],
    ]
      .map(([title, n]) => `<div>${sub(title)}<b>${n}</b></div>`)
      .join("")}
    </div>` +
    sub(
      `主地址 ${t.direct} · 备用 ${t.backup} · 无匹配 ${t.empty} · 未变化 ${t.unchanged} · 触发重试 ${t.retried} · 重试后可用 ${t.recovered_on_retry}`,
    );
  const comparison = prev
    ? sub("与 " + collectionLabel(prev) + " 共有的订阅对比。未参加本批的订阅不计为失败。") +
      `<div class="sub">${Object.entries(batch.changes)
        .map(([k, n]) => tag(k + " " + n, changeTone(k)))
        .join("")}</div>` +
      (batch.excluded.length ? sub("本批未参加　" + batch.excluded.join("、")) : "")
    : sub("还没有更早的全量采集可以对比。");
  const notes = batch.notes
    .map(
      (
        n,
      ) => `<details class="batchNote"><summary>${esc(n.label)} · ${n.count} 个${n.backup ? "，其中 " + n.backup + " 个备用可用" : ""}</summary>${sub(n.advice)}
    <p class="hostList">${n.hosts.map(esc).join("　")}</p></details>`,
    )
    .join("");
  const filters = `<div class="actions"><input id="batchSearch" class="grow" type="search" aria-label="查找本批来源" placeholder="查找名称、域名或失败原因">${optionsFor("batchStatus", "批次状态", ["全部", "有变化", "原有订阅", "主地址可用", "备用可用", "失败", "无匹配", "触发重试"], "全部")}</div>`;
  show(
    collectionLabel(r),
    panel("本批结果", totals + comparison + header) +
      (notes ? panel("首选地址的问题", notes) : "") +
      panel("逐源结果", filters + '<div id="batchRows"></div>'),
  );
  $("#batchStatus").onchange = batchRows;
  $("#batchSearch").oninput = batchRows;
  batchRows();
}
function downloadBatch() {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(batchData, null, 2)], { type: "application/json" }));
  a.download = "pulsepress-collection-" + batchData.current.id + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

function initialLine(item) {
  const now = item.latest,
    before = item.previous;
  const primary = !item.enabled
    ? tag("已停用")
    : !now
      ? tag("未检测")
      : tag(item.recovered ? "主地址恢复" : now.label, now.direct ? "green" : "orange");
  const alternate = now?.alternate_code
    ? sub(
        "备用地址　" +
          (now.alternate_host || "未记录") +
          " · " +
          (now.alternate_http || "未连接") +
          " · " +
          (now.backup ? "有数据" : now.alternate_label || "未取得数据"),
      )
    : "";
  return `<article class="item accessLine">
    <div class="spread">${btn(item.name, "diagnose:" + item.id, "title")}<div class="badges">${primary} ${item.enabled && now?.backup ? tag("仅备用可用", "blue") : ""}</div></div>
    <div class="accessHost">${esc(item.host)}${now?.http ? "　" + esc(now.http) : ""}</div>
    ${now ? sub("最近检测 " + longDate(now.at) + " · " + now.qualified + " 条" + (!item.enabled ? " · " + now.label : "")) : ""}
    ${alternate}
    ${now?.advice && item.enabled && (now.code !== "proxy_denied" || !now.denied.length) ? sub(now.advice) : ""}
    ${before ? sub("上次 " + longDate(before.at) + " · " + before.label + (before.backup ? " · 备用可用" : "")) : ""}
  </article>`;
}
async function showInitialAccess() {
  const request = ++collectionRequest;
  const data = await api("source-access");
  if (request !== collectionRequest) return;
  const counts = `<div class="insightStats">${[
    ["主地址可用", data.direct + " / " + data.enabled],
    ["仅备用可用", data.backup],
    ["无合格数据", data.no_data],
    ["主地址恢复", data.recovered],
  ]
    .map(([name, n]) => `<div>${sub(name)}<b>${n}</b></div>`)
    .join("")}</div>`;
  const actions = `<div class="actions accessActions">${data.enabled ? btn("复测 " + data.enabled + " 个原有订阅", "recheckGroup:原有订阅复测", "primary", "refresh") : ""}${btn("刷新结果", "initialAccess", "link")}${btn("查看采集记录", "collections", "link")}</div>`;
  const denied = data.proxy_hosts;
  const hostList = denied.length
    ? panel(
        "代理拒绝的域名 · " + denied.length,
        sub("代理拒绝了下列主地址或备用地址的连接，站点本身的状态未知。") +
          `<textarea id="sourceHosts" class="hostList" aria-label="代理拒绝的域名" rows="4" readonly>${esc(denied.join("\n"))}</textarea>` +
          sub("核对网络配置并使其生效后，再点击复测。复制域名不会修改网络权限。"),
        btn("复制域名", "copy:sourceHosts"),
      )
    : "";
  show(
    "原有订阅诊断",
    panel(
      "最近一次结果",
      counts +
        sub(
          "已检测 " +
            data.checked +
            " / " +
            data.enabled +
            " 个已启用订阅。上次未取得主地址条目，本次从主地址重新取得，才算恢复。",
        ) +
        actions,
    ) +
      hostList +
      panel(
        "按订阅核对",
        sub("选择订阅名称查看原地址和记录。仅有目录线索时，主地址仍记为未取得数据。") +
          `<div id="accessItems">${data.items.map(initialLine).join("")}</div>`,
      ),
  );
}
