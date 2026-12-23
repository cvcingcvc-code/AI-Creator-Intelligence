/* Human selections use the current lead observation and an optimistic revision, never free-form claims. */
function anglePanel(tid, data, ref) {
  if (!data || (!data.options.length && !data.log.length)) return "";
  const { locked, pinned, expired, options, revision, log } = data;
  const status = locked ? "已有稿件" : expired ? "需重选" : pinned ? "已手选" : "自动推荐";
  const message = locked
    ? "已有稿件保留当时的角度。补写另一平台时沿用首稿的材料。"
    : expired
      ? "原始材料已变化，暂不创作。请对照当前来源后重新选择，或恢复自动。"
      : "选择后会更新两平台的写作方向和评分。自动队列仍会跳过已写过的知识点。";
  const reset = pinned && !locked ? btn("恢复自动", "setAngle:" + tid + ":", "link") : "";
  const selectButton = (item) =>
    locked
      ? ""
      : item.active && pinned && !expired
        ? tag("已固定", "green")
        : btn(
            item.active && !expired ? "固定此角度" : "选这个角度",
            "setAngle:" + tid + ":" + item.key,
            "angleAction",
          );
  const cards = options
    .map((item) => {
      const history = item.history;
      const existing = history.count
        ? `<details class="anglePriors"><summary>曾写过 ${history.count} 篇 · 查看最近稿件</summary>${history.recent.map((a) => row(btn(a.title, "edit:" + a.id, "link") + sub(a.platform + " · " + stamp(a.created)), tag(a.state))).join("")}</details>`
        : "";
      const pos = item.quote.indexOf(item.anchor);
      const quote =
        pos < 0
          ? esc(item.quote)
          : esc(item.quote.slice(0, pos)) +
            "<mark>" +
            esc(item.anchor) +
            "</mark>" +
            esc(item.quote.slice(pos + item.anchor.length));
      return `<article class="angleItem${item.active && !expired ? " isActive" : ""}" data-key="${esc(item.key)}">
      <div class="spread"><div><b>${esc(item.concept)}</b> ${item.active && !expired ? tag("当前", "blue") : ""}</div>${selectButton(item)}</div>
      <p class="angleQuote" dir="auto">${quote}</p>
      <p>${tag("公众号", "green")} ${esc(item.wx)}</p><p>${tag("小红书", "pink")} ${esc(item.xhs)}</p>
      <details><summary>场景与局限</summary>${sub(item.example)}${sub("留意 · " + item.risk)}</details>
      ${existing}</article>`;
    })
    .join("");
  const timeline = log.length
    ? `<details class="angleHistory"><summary>最近选择</summary>${log.map((r) => row("<b>" + esc(r.concept || "恢复自动") + "</b>" + (r.anchor ? sub(r.field + " · " + r.anchor) : ""), esc(longDate(r.created)))).join("")}</details>`
    : "";
  return `<section class="panel" id="angles" data-revision="${esc(revision)}">
    <div class="sectionhead"><h2>写作角度 ${tag(status, expired && !locked ? "orange" : "blue")}</h2>${reset}</div>
    ${sub(message)}
    ${ref ? '<div class="sub">' + tag(ref.channel, ref.original ? "green" : ref.eligible ? "blue" : "orange") + link(ref.name, ref.url) + (!ref.eligible ? "<span>仅有间接线索，写稿前请查找原始出处</span>" : "") + "</div>" : ""}
    <div class="angleGrid">${cards}</div>${timeline}
  </section>`;
}
async function setAngle(id, key) {
  const view = $("#angles");
  if (!view) return;
  const response = await api("topic/" + id + "/angle", { key, revision: view.dataset.revision });
  await refresh();
  if (modal.open && view.isConnected) await topic(id);
  toast(response.message);
}
