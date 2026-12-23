/* Show saved artwork with the article revision it belongs to. */
function gallery(list, article = null) {
  if (!list.length) return blank("请先生成配图");
  const canMove = article?.platform === "小红书" && article.state !== "已发布";
  return `<div class="gallery">${list
    .map((v, i) => {
      const path = article
        ? `/api/article/${article.id}/versions/${article.rev}/image/${v.id}`
        : `/api/image/${v.id}`;
      const move = canMove
        ? `<div class="actions">${i > 0 ? btn("前移", "move:" + v.id + ":-1") : ""}${i < list.length - 1 ? btn("后移", "move:" + v.id + ":1") : ""}</div>`
        : "";
      return `<div class="tile" draggable="${canMove}" data-asset="${v.id}"><img loading="lazy" draggable="false" src="${path}.png" alt="${esc(v.heading)}"><div class="actions">${btn(i + 1 + " · " + v.kind, "image:" + v.id, "link")}<a href="${path}.png" download="PulsePress-${v.id}.png">PNG</a><a href="${path}.svg" download="PulsePress-${v.id}.svg">SVG</a></div>${move}</div>`;
    })
    .join("")}</div>`;
}

function picturePanel(draft) {
  const { article: a, assets, watermark } = draft;
  const locked = a.state === "已发布",
    wx = a.platform === "微信";
  if (!assets.length) return blank("请先生成配图");
  const note = locked
    ? "已发布的图文只读。"
    : wx
      ? "点击图片下方名称编辑。"
      : "可拖动排序或按前移、后移。点击名称编辑。";
  const mark = locked
    ? sub("水印 · " + (watermark || "无"))
    : `<details class="draftMark"><summary>本稿水印 · ${esc(watermark || "无")}</summary>
    <div class="form">${field("仅修改本稿全部图片，最多 30 个字，留空即移除", "articleMark", watermark)}
    <div class="actions">${btn("更新本稿水印", "saveMark", "primary")}${btn("重置输入", "resetMark")}</div></div></details>`;
  return sub(note) + mark + gallery(assets, a);
}
function markChanged() {
  return !!(modal.open && $("#articleMark") && $("#articleMark").value !== editing?.watermark);
}
async function saveMark() {
  const a = editing.article;
  if (dirty() || factFormOpen() || proposalChanged()) return toast("请先保存正文或处理核对、改写意见");
  const watermark = $("#articleMark").value.trim();
  if ([...watermark].length > 30) return toast("水印最多 30 个字");
  if (watermark === editing.watermark) return toast("本稿水印没有变化");
  if (!confirm("更新本稿全部配图的水印并生成一个待审核的新版本？")) return;
  await changed("article/" + a.id + "/watermark", { rev: a.rev, watermark }, a.id);
  modal.querySelector(".draftMark")?.scrollIntoView({ block: "center" });
}
async function moveCard(from, to) {
  const { article: a, assets } = editing;
  if (a.platform !== "小红书" || a.state === "已发布") return;
  if (editorPending()) return toast("请先保存正文和水印，处理核对、改写意见");
  const ids = assets.map((v) => v.id);
  if (from < 0 || to < 0 || to >= ids.length || from === to) return;
  ids.splice(to, 0, ids.splice(from, 1)[0]);
  await changed("order/" + a.id, { rev: a.rev, ids }, a.id);
  modal.querySelector(`[data-asset="${ids[to]}"]`)?.scrollIntoView({ block: "center" });
}

function imageData() {
  return {
    rev: activeVisual.rev,
    ...getFields(["heading", "content", "accent", "template"]),
    remove_artwork: !!$("#removeArt")?.checked,
    theme: $("#artTheme").value,
    motif: $("#artSymbol").value,
    sync_theme: !!$("#syncColors")?.checked,
  };
}
function pictureChanged() {
  return !!(
    modal.open &&
    $("#pictureEditor") &&
    activeVisual &&
    JSON.stringify(imageData()) !== activeVisual.initial
  );
}
function editorPending() {
  return !!(dirty() || factFormOpen() || proposalChanged() || markChanged() || pictureChanged());
}
function imageHelp() {
  const choice = $("#template").value;
  const labels = {
    对比: "左右两栏 · 用 | 分隔两项",
    架构: "应用 | 服务 | 基础",
    流程: "起点 | 过程 | 结果",
    时间线: "最初 | 之后 | 现在",
  };
  $("#templateHelp").textContent = labels[choice] || "内容可手动换行。";
  $("#symbolSlot").hidden =
    !["封面", "知识"].includes(choice) ||
    $("#artTheme").value === "经典" ||
    (activeVisual.illustrated && !$("#removeArt")?.checked);
}
async function imageEditor(id) {
  const saved = await api("image/" + id),
    v = saved.asset,
    locked = saved.state === "已发布";
  if (modal.open && $("#body") && editing?.article.id === v.article && editing.article.rev !== saved.rev)
    return toast("稿件已有更新，请重新打开");
  activeVisual = { ...v, rev: saved.rev };
  const options = v.kind === "封面" ? ["封面"] : ["知识", "流程", "架构", "时间线", "对比"];
  const art = v.illustrated
    ? `<label class="checkField"><input type="checkbox" id="removeArt">移除插画，恢复程序图形</label>`
    : "";
  const title = locked ? "查看图片" : "编辑配图";
  const canIllustrate = !locked && v.kind === "封面" && S.models.IMAGE && saved.state === "待审核";
  const description = saved.platform + " · " + v.kind + " · v" + saved.rev;
  const src = `/api/article/${v.article}/versions/${saved.rev}/image/${id}.png`;
  show(
    title + " · " + description,
    `<div id="pictureEditor" class="cols">
     <div class="imageCanvas"><img class="thumb" id="imagePreview" src="${src}" alt="${esc(v.heading)}"><p class="muted" id="imageStatus" aria-live="polite">已保存的配图 · 水印 ${esc(saved.watermark || "无")}</p></div>
     <div class="form">${field("图上标题", "heading", v.heading, "area")}${field("内容", "content", v.content, "area")}
     <div class="cols">${field("强调色", "accent", v.accent, "color")}<label><span>版式</span>${select("template", options, v.template)}</label></div>
     <p class="muted" id="templateHelp"></p>${locked ? "" : art}
     <div class="cols"><label><span>画面主题</span>${select("artTheme", Object.keys(saved.themes), v.theme)}</label>
     <label id="symbolSlot"><span>图形</span>${select("artSymbol", saved.motifs, v.motif)}</label></div>
     ${locked ? "" : '<label class="checkField"><input type="checkbox" id="syncColors">将主题和强调色应用到本稿全部图片</label><p class="muted">预览只显示本张。新版将自动调整颜色对比度。</p>'}
     <div class="actions">${locked ? "" : btn("预览效果", "imagePreview") + btn("保存并重新生成", "redraw", "primary")}
     ${canIllustrate ? btn("AI 插画", "aiimage") : ""}${btn("返回稿件", "edit:" + v.article)}</div></div></div>`,
  );
  activeVisual.initial = JSON.stringify(imageData());
  imageHelp();
  if (locked)
    $$("#pictureEditor input,#pictureEditor textarea,#pictureEditor select").forEach((el) => {
      el.disabled = true;
    });
  $("#pictureEditor").addEventListener("input", (event) => {
    if (event.target.id === "artTheme") $("#accent").value = saved.themes[event.target.value];
    imageHelp();
    $("#imageStatus").textContent = "输入已变更，请重新预览。";
  });
}

async function previewPicture() {
  const info = activeVisual,
    payload = imageData(),
    image = $("#imagePreview");
  const response = await api("image/" + info.id + "/preview", payload, true);
  const reader = new FileReader();
  reader.onload = () => {
    if (
      !image.isConnected ||
      !modal.open ||
      activeVisual !== info ||
      JSON.stringify(payload) !== JSON.stringify(imageData())
    )
      return;
    image.src = reader.result;
    image.alt = payload.heading;
    $("#imageStatus").textContent = pictureChanged() ? "当前预览 · 尚未保存" : "当前预览 · 与已保存内容一致";
    image.scrollIntoView({ block: "nearest" });
  };
  reader.onerror = () => toast("无法读取预览图");
  reader.readAsDataURL(response);
}

function historyRows(draft) {
  const { article: a, versions } = draft;
  return (
    versions
      .map((v) => {
        const summary = `<b>v${v.rev} · ${esc(v.purpose)}${v.source_rev ? " · 来自 v" + v.source_rev : ""}</b>${sub(stamp(v.created) + " · " + (v.images === null ? "仅文字" : v.images + " 张图") + " · " + v.snapshot.title)}`;
        const controls =
          v.rev === a.rev
            ? tag("当前版", "blue")
            : `<div class="actions">${btn("比较", "compare:" + v.rev)}${a.state === "已发布" ? "" : btn("载入文字", "version:" + v.rev, "link")}</div>`;
        return row(summary, controls);
      })
      .join("") + (versions.at(-1)?.rev > 1 ? btn("更多历史版本", "older", "link") : "")
  );
}
async function olderHistory() {
  const current = editing,
    list = $("#versionList");
  const more = await api("article/" + current.article.id + "/versions?before=" + current.versions.at(-1).rev);
  if (!list.isConnected || current !== editing) return;
  if (!more.length) {
    list.querySelector('[data-do="older"]')?.remove();
    return toast("没有更早的记录");
  }
  current.versions.push(...more);
  list.innerHTML = historyRows(current);
}
let historyScroll = 0;
async function compareVersion(target) {
  const a = editing.article,
    sheet = modal.querySelector(".sheet");
  const diff = await api("article/" + a.id + "/versions/" + target);
  if (!sheet.isConnected || !modal.open || editing.article !== a || $("#compareView")) return;
  if (diff.rev !== a.rev) return toast("稿件已有更新，请重新打开");
  const view = document.createElement("div");
  view.id = "compareView";
  historyScroll = modal.scrollTop;
  const gallery = diff.assets
    .map((v) => {
      const src = `/api/article/${a.id}/versions/${target}/image/${v.id}`;
      return `<div class="tile"><a href="${src}.png" target="_blank" rel="noreferrer noopener"><img loading="lazy" src="${src}.png" alt="${esc(v.heading)}"></a>
      <div class="actions">${tag(v.position + 1 + " · " + v.kind)}<a href="${src}.png" download="v${target}-${v.id}.png">PNG</a><a href="${src}.svg" download="v${target}-${v.id}.svg">SVG</a></div>
      ${sub(v.changes.length ? "变化 · " + v.changes.join("、") : "配图参数相同")}</div>`;
    })
    .join("");
  const text = diff.text
    .map((field) => `<h3>${esc(field.label)}</h3><div class="paragraphDiff">${diffHtml(field.parts)}</div>`)
    .join("");
  const old = diff.previous;
  const mark = diff.archived
    ? "水印 · " + (diff.watermark || "无") + (diff.mark_changed ? "（已变化）" : "")
    : "这个版本只存有文字，无法还原当时配图。";
  const buttons = diff.choices
    .map((mode, i) => btn("恢复" + mode, "restore:" + target + ":" + mode, i ? "" : "primary"))
    .join("");
  const pending = editorPending();
  view.innerHTML = `<div class="spread item"><h2>当前 v${a.rev} → 历史 v${target}</h2>${btn("返回编辑", "backCompare")}</div>
    ${pending ? sub("仅比较已保存的内容，未保存的输入仍保留在编辑器中。请先处理输入再恢复。") : ""}
    ${panel("文字差异", text ? sub("删除线标出当前版的文字，下划线标出历史版的文字。") + text : sub("两版文字相同。"))}
    <details><summary>阅读 v${target} 全文</summary><h3>${esc(old.title)}</h3>${sub(old.intro)}<p class="pastText">${esc(old.body)}</p>${sub(old.tags)}${sub(old.comment)}</details>
    ${panel("v" + target + " 配图", sub(mark) + (gallery ? `<div class="gallery">${gallery}</div>` : "") + (gallery && !diff.compatible ? sub("图片集合不一致，仅可查看。") : ""))}
    <div class="actions">${btn("返回编辑", "backCompare")}${pending ? "" : buttons}</div>
    ${buttons && !pending ? sub("恢复后生成新版本，旧记录全部保留。新版本需要重新审核。") : ""}`;
  sheet.hidden = true;
  modal.append(view);
  modal.scrollTop = 0;
}
function backCompare() {
  $("#compareView")?.remove();
  modal.querySelector(".sheet").hidden = false;
  modal.scrollTop = historyScroll;
}
async function restoreVersion(target, mode) {
  if (editorPending()) return toast("请先保存修改或处理未提交的意见");
  const a = editing.article;
  if (!confirm(`确认恢复 v${target} 的${mode}？将创建待审核的新版本，保留当前稿。`)) return;
  await changed("article/" + a.id + "/restore", { rev: a.rev, target, mode }, a.id);
}
