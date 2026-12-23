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
      ) + toolbar,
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
