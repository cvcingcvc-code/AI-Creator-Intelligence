/* Keep unsaved content in the editor. The preview and rewrite endpoints only return proposals. */
let proposal = null,
  undoEdit = null,
  previewScroll = 0;
const editModes = ["口语化", "拆分长句", "解释术语", "补充练习", "去掉夸张", "提出问题"];

function editorTools() {
  return `<div class="actions editbar">${btn("切换富文本 / Markdown", "rich")}${btn("选段改写", "rewrite", "", "bolt")}
    <span id="revert" hidden>${btn("撤销改写", "undoEdit", "link")}</span></div>
    <div id="toolbar" class="actions" hidden>${btn("加粗", "format:bold")}${btn("小标题", "format:h2")}${btn("段落", "format:p")}</div>
    <div id="rich" hidden class="rich" contenteditable="true" aria-label="富文本正文"></div>`;
}

function draftChanged() {
  const metrics = $("#draftMetrics");
  if (!metrics) return;
  const wx = editing.article.platform === "微信",
    titleSize = [...$("#title").value.trim()].length,
    count = [...$("#body").value].length;
  const min = wx ? 800 : 300,
    max = wx ? 1600 : 700,
    cap = wx ? 64 : 20;
  metrics.innerHTML =
    tag(`正文 ${count} 字 · 建议 ${min} 至 ${max}`, count >= min && count <= max ? "blue" : "orange") +
    tag(`标题 ${titleSize} / ${cap}`, titleSize > cap ? "orange" : "blue") +
    tag(dirty() ? "未保存" : "已保存 v" + editing.article.rev, dirty() ? "orange" : "green");
  if (undoEdit && undoEdit.current !== $("#body").value) undoEdit = null;
  if ($("#revert")) $("#revert").hidden = !undoEdit;
  if (proposal && proposal.value !== $("#body").value) clearProposal();
}
function initEditor() {
  proposal = null;
  undoEdit = null;
  for (const [id, limit] of Object.entries({ body: 50000, title: 160, intro: 400, tags: 300, comment: 800 })) {
    const el = $("#" + id);
    el.maxLength = limit;
    el.addEventListener("input", draftChanged);
  }
  const trigger = $('[data-do="rewrite"]');
  if (trigger) trigger.addEventListener("mousedown", (evt) => evt.preventDefault());
  draftChanged();
}

function clearProposal() {
  proposal = null;
  if ($("#rewriteSlot")) $("#rewriteSlot").replaceChildren();
}
function closeProposal() {
  if (
    proposal &&
    $("#suggestion")?.value !== undefined &&
    proposal.suggestion !== $("#suggestion").value &&
    !confirm("放弃在建议框中的修改？")
  )
    return;
  clearProposal();
  $("#body")?.focus();
}

function selectSegment() {
  const el = $("#body"),
    value = el.value;
  let start = el.selectionStart,
    end = el.selectionEnd;
  if (!$("#rich").hidden) {
    const sel = window.getSelection();
    if (
      !sel.rangeCount ||
      sel.isCollapsed ||
      !$("#rich").contains(sel.anchorNode) ||
      !$("#rich").contains(sel.focusNode)
    )
      throw Error("请在富文本中选中文字，也可以切回 Markdown 选择整段");
    const selected = sel.toString();
    start = value.indexOf(selected);
    end = start + selected.length;
    if (start < 0 || start !== value.lastIndexOf(selected))
      throw Error("选段跨越排版标记或有多处重复，请在 Markdown 中精确选择");
    rich();
    el.setSelectionRange(start, end);
  }
  if (start === end) {
    start = value.lastIndexOf("\n", start - 1) + 1;
    end = value.indexOf("\n", end);
    if (end < 0) end = value.length;
    el.setSelectionRange(start, end);
  }
  const body = value.slice(start, end);
  if (!body.trim()) throw Error("请选中一段文字或把光标放在要修改的段落");
  if ([...body].length > 2000) throw Error("一次最多改写 2000 字，请缩短选段");
  return { value, body, start, end, article: editing.article.id, rev: editing.article.rev };
}

function diffHtml(changes) {
  return changes
    .map((v) =>
      v.kind === "delete"
        ? `<del>${esc(v.text)}</del>`
        : v.kind === "insert"
          ? `<ins>${esc(v.text)}</ins>`
          : esc(v.text),
    )
    .join("");
}
function modelForEdit() {
  const role = modelRole("TEXT");
  const slot = role?.slots?.find((v) => v.slot === role.slot);
  if (!role?.ready || !slot) return null;
  return { provider: slot.provider, model: role.model, local: slot.provider === "local" };
}
async function startRewrite() {
  if (proposal && !confirm("重新选择段落并放弃上一条建议？")) return;
  const info = selectSegment(),
    model = modelForEdit();
  proposal = info;
  $("#rewriteSlot").innerHTML = `<div class="rewritePane">
    <div class="spread"><strong>选段改写</strong>${btn("取消", "discardProposal", "link")}</div>
    <div class="actions rewriteControls">${optionsFor("rewriteMode", "改写方式", editModes, "口语化")}${btn("本地建议", "askLocal")}
        ${model ? btn("请模型改写", "askModel", "", "bolt") : ""}</div>
    ${sub(model ? "模型 " + model.provider + " · " + model.model + "。仅在点「请模型改写」时发送选段和写作偏好，补充练习会带上本稿的练习。" : "使用本地规则。可在模型与系统设置启用正文模型。")}
    <div id="rewriteResult" aria-live="polite"></div>
  </div>`;
  $("#rewriteMode").onchange = () => suggest(false).catch((e) => toast(e.message));
  $("#rewriteSlot").scrollIntoView({ block: "center" });
  await suggest(false);
}

async function suggest(useModel) {
  const current = proposal,
    area = $("#rewriteResult");
  if (!current || current.busy || !area) return;
  const mode = $("#rewriteMode").value;
  if ($("#suggestion") && current.suggestion !== $("#suggestion").value && !confirm("替换手动调整过的建议？")) {
    $("#rewriteMode").value = current.mode;
    return;
  }
  const model = modelForEdit();
  if (
    useModel &&
    (!model || (!model.local && !confirm("将向所选外部模型发送选段和写作偏好，占用已启用的额度。确定继续？")))
  )
    return;
  current.mode = mode;
  current.busy = true;
  const controls = $$(".rewriteControls button, .rewriteControls select");
  controls.forEach((v) => (v.disabled = true));
  area.textContent = useModel ? "正在请求模型，原文保持不变…" : "正在生成本地建议…";
  try {
    const request = { article: current.article, rev: current.rev, body: current.body, mode, use_model: useModel };
    if (useModel)
      request.request_id = Array.from(crypto.getRandomValues(new Uint32Array(4)), (x) => x.toString(16)).join("-");
    const result = await api("rewrite", request);
    if (!area.isConnected || proposal !== current || $("#body").value !== current.value) return;
    current.suggestion = result.body;
    const detail =
      tag(result.method, result.locked ? "orange" : "blue") + sub(result.message) + callLine(result.call);
    if (result.locked) {
      area.innerHTML = detail;
      return;
    }
    const changed = result.body !== current.body;
    area.innerHTML =
      detail +
      `<div class="rewriteGrid">
      <div><b>${changed ? "改动对照" : "原文"}</b>
        <div class="paragraphDiff">${diffHtml(result.changes)}</div>
        ${changed ? sub("删除线为原文，绿色下划线为建议。") : ""}</div>
      <div>${field("建议内容 · 可继续修改", "suggestion", result.body, "area")}</div>
    </div>
    <div class="actions">${btn("采用这段", "acceptProposal", "primary")}${btn("保留原文", "discardProposal")}${btn("复制建议", "copy:suggestion", "link")}</div>`;
    $("#suggestion").maxLength = 2400;
    area.parentElement.scrollIntoView({ block: "center" });
  } catch (e) {
    if (area.isConnected) area.textContent = e.message;
  } finally {
    current.busy = false;
    controls.forEach((v) => (v.disabled = false));
  }
}

function acceptProposal() {
  const field = $("#body"),
    current = proposal,
    value = $("#suggestion")?.value;
  if (!value?.trim()) return toast("建议内容不能为空");
  if (!current || field.value !== current.value || editing.article.rev !== current.rev)
    return toast("正文或版本已变化，请重新选段");
  if (value === current.body) return toast("这段和原文相同");
  if (field.value.length + value.length - current.body.length > 50000) return toast("正文超过 50000 字");
  if (!$("#rich").hidden) rich();
  field.setRangeText(value, current.start, current.end, "select");
  undoEdit = { original: current.value, current: field.value, start: current.start, end: current.end };
  clearProposal();
  draftChanged();
  field.focus();
  toast("已替换选段，保存草稿后形成新版本");
}
function undoProposal() {
  if (!undoEdit || undoEdit.current !== $("#body").value) return toast("正文已修改，请从版本记录查看先前的内容");
  if (!$("#rich").hidden) rich();
  const el = $("#body");
  el.value = undoEdit.original;
  el.setSelectionRange(undoEdit.start, undoEdit.end);
  el.focus();
  undoEdit = null;
  clearProposal();
  draftChanged();
  toast("已恢复改写前的内容");
}

async function mobilePreview() {
  const sheet = modal.querySelector(".sheet"),
    a = editing.article,
    fields = articleData();
  const data = await api("article/" + a.id + "/preview", { ...fields, rev: a.rev });
  if (!sheet.isConnected || !modal.open || editing.article !== a) return;
  const temp = document.createElement("div");
  temp.id = "livePreview";
  previewScroll = modal.scrollTop;
  sheet.hidden = true;
  const images = editing.assets.map(
    (v, i) =>
      `<img class="thumb" alt="${esc(v.heading)}" src="/api/article/${a.id}/versions/${a.rev}/image/${v.id}.png">`,
  );
  const wx = a.platform === "微信";
  temp.innerHTML = `<div class="previewTop actions">${btn("返回编辑", "backPreview")}${tag(data.saved ? "已保存 · v" + a.rev : "预览未保存的修改", data.saved ? "blue" : "orange")}</div>
    ${wx && fields.intro ? `<div class="previewSummary">${images[0] || ""}<b>摘要</b>${sub(fields.intro)}</div>` : ""}
    <div class="phone">
      ${!wx ? `<div class="slideStrip" tabindex="0">${images.join("")}</div>` + sub("左右滑动查看全部 " + images.length + " 张卡片") : ""}
      ${data.html}
      ${!wx ? `<p class="previewTags">${esc(fields.tags)}</p>` : ""}
    </div>
    ${!wx && fields.comment ? `<div class="previewSummary"><b>首评建议</b>${sub(fields.comment)}</div>` : ""}
    <div class="previewTop">${btn("返回编辑", "backPreview")}</div>`;
  modal.append(temp);
  modal.scrollTop = 0;
}

function returnToEditor() {
  $("#livePreview")?.remove();
  modal.querySelector(".sheet").hidden = false;
  modal.scrollTop = previewScroll;
}

async function copyLayout(a) {
  if (dirty()) return toast("请先保存，再复制这一版的公众号排版");
  if (!window.ClipboardItem || !navigator.clipboard?.write)
    return toast("当前浏览器不支持富文本剪贴板，请导出 HTML");
  const layout = fetch("/api/export/" + a.id + "/html?rev=" + a.rev).then(async (r) => {
    if (!r.ok) throw Error("排版读取失败");
    const text = await r.text();
    return new Blob([text.replace(/^<meta charset="UTF-8">/i, "")], { type: "text/html" });
  });
  await navigator.clipboard.write([
    new ClipboardItem({ "text/html": layout, "text/plain": new Blob([a.body], { type: "text/plain" }) }),
  ]);
  toast("已复制图文排版，请在公众号后台核对图片是否保留");
}
window.addEventListener("beforeunload", (e) => {
  if (modal.open && (editorPending() || stylePending())) {
    e.preventDefault();
    e.returnValue = "";
  }
});

function proposalChanged() {
  return !!(modal.open && proposal && $("#suggestion") && proposal.suggestion !== $("#suggestion").value);
}
