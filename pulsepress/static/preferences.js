/* Originals stay on the server. Their summaries and the two writing profiles have separate controls. */
const profilePlatform = (p) => (p === "微信" ? "微信公众号" : p);
const stylePick = (label, id, options, active) =>
  `<label><span>${esc(label)}</span>${select(id, options, active)}</label>`;
const checkOption = (id, label, checked) =>
  `<label class="checkField"><input id="${id}" type="checkbox" ${checked ? "checked" : ""}>${esc(label)}</label>`;
const colorDot = (color) => `<i class="styleDot" style="background:${esc(color)}"></i>`;
function sampleLine(p) {
  const stats = p.prefs;
  const label = stats.配色
    ? `<div class="swatchLine">${stats.配色.map(colorDot).join("")}</div>`
    : sub(
        `问句数 ${stats.问句数 || 0}　${p.kind === "标题" ? "标题数 " + stats.标题数 + "　中位长度 " + stats.标题字数中位数 + " 字" : "平均句长 " + stats.平均句长 + " 字　分段 " + stats.分段数}`,
      );
  return row(
    `<b>${esc(p.name)}</b><div class="sub">${tag(p.kind)}${tag(profilePlatform(p.platform), p.platform === "微信" ? "green" : p.platform === "小红书" ? "pink" : "blue")}${!p.enabled ? tag("停用", "orange") : ""} v${p.rev}</div>${label}`,
    btn("查看与编辑", "sample:" + p.id, "link"),
  );
}
let styleListPage = 1;
let profileEdit = null,
  ruleEdit = null;
function stylePanel() {
  return panel(
    "个人风格库",
    `<div class="form styleHub">
      ${sub("按平台调整推荐标题、分段和配色，保存前先试排。偏好单独保存，只影响后续新稿。")}
      <div class="actions">${btn("公众号偏好", "preferences:微信", "", "doc")}${btn("小红书偏好", "preferences:小红书")}</div>
      <div class="form" id="styleImport"><h3>导入自己的作品</h3>
      <div class="styleFields">${stylePick("文字类型", "sampleKind", ["文章", "标题", "笔记"], "文章")}${stylePick("适用平台", "samplePlatform", ["通用", "微信", "小红书"], "通用")}</div>
      ${field("参考名称", "styleName")}
      <label><span>原创内容</span><textarea id="styleText" maxlength="50000" placeholder="粘贴文章或笔记。导入一组标题时每行写一条。"></textarea></label>
      <label><span>也可以选择 TXT、Markdown、JPEG 或 PNG</span><input type="file" id="ref" accept=".txt,.md,image/jpeg,image/png"></label>
      ${sub("选择文件后优先使用文件。图片自动提取主色。原文和原图只存本机，启用的统计可供写作模型参考。")}
      ${btn("导入原创参考", "style")}</div>
      <div id="styleSamples">${S.profiles.slice(0, 5).map(sampleLine).join("") || sub("还没有导入参考。无需样本也能设置偏好。")}${S.profiles.length > 5 ? btn("查看全部参考", "stylePage:1", "link") : ""}</div>
    </div>`,
  );
}
async function refreshSamples(page = 1) {
  const samples = await api("style?page=" + page);
  styleListPage = samples.page;
  if (!$("#styleSamples")) return;
  if (page === 1) S.profiles = samples.items;
  $("#styleSamples").innerHTML =
    samples.items.map(sampleLine).join("") +
    `<div class="actions">${page > 1 ? btn("上一页", "stylePage:" + (page - 1), "link") : ""}${tag(samples.page + " / " + samples.pages + "　共 " + samples.total + " 份")}${page < samples.pages ? btn("下一页", "stylePage:" + (page + 1), "link") : ""}</div>`;
}
async function importStyle() {
  // Snapshot the whole form before awaiting a local file read or a server response.
  const form = $("#styleImport"),
    ref = $("#ref"),
    kind = $("#sampleKind").value,
    platform = $("#samplePlatform").value,
    file = ref.files[0],
    rawName = $("#styleName").value,
    name = rawName.trim(),
    text = $("#styleText").value;
  let data;
  if (file?.type.startsWith("image/")) {
    if (file.size > 6000000) return toast("参考图最大为 6 MB");
    const params = new URLSearchParams({ platform, name: name || "图片参考" });
    const res = await fetch("/api/style/image?" + params, {
      method: "POST",
      headers: { "X-Pulse": "1" },
      body: file,
    });
    data = await res.json();
    if (!res.ok) throw Error(typeof data.detail === "string" ? data.detail : "导入图片失败，请检查文件和名称");
  } else {
    if (file && (file.size > 220000 || !/\.(md|txt)$/i.test(file.name)))
      return toast("请选择 UTF-8 的 txt 或 md，最多五万字");
    const content = file ? new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()) : text;
    if (!content.trim()) return toast("请填写原创内容或选择一个文件");
    data = await api("style", { name: name || "原创" + kind, content, kind, platform });
  }
  if (!form.isConnected) return;
  // Release only the submitted input. Keep a replacement file or text typed in flight.
  if (file && ref.files[0] === file) ref.value = "";
  if (!file && $("#styleText").value === text) $("#styleText").value = "";
  if ($("#styleName").value === rawName) $("#styleName").value = "";
  await refreshSamples();
  toast(data.message);
}
function sampleInput() {
  const edit = {
    rev: profileEdit.rev,
    name: $("#originalName").value,
    platform: $("#originalPlatform").value,
    enabled: $("#originalEnabled").checked,
    kind: $("#originalKind")?.value || "图片",
  };
  if ($("#originalText")) edit.content = $("#originalText").value;
  return edit;
}
function styleHistory(entries, prefix, current, selected, defaults = false) {
  const rows = defaults ? [...entries, { rev: 0, action: "默认偏好" }] : entries;
  if (rows.length <= 1) return "";
  return `<details class="styleRecord"><summary>历史版本 · ${rows.length} 份</summary>${rows.map((v) => row(`v${v.rev}　${esc(v.action)}　${v.created ? stamp(v.created) : ""}${v.rev === current ? tag("当前", "green") : ""}`, v.rev === selected ? tag("查看中") : btn("查看", prefix + v.rev, "link"))).join("")}</details>`;
}
function stylePending() {
  return !!(
    modal.open &&
    (($("#sampleEdit") && profileEdit.saved !== JSON.stringify(sampleInput())) ||
      ($("#ruleEditor") && ruleEdit.saved !== JSON.stringify(ruleInputs())))
  );
}
async function editSample(id, target) {
  const view = await api(`style/sample/${id}/detail${target ? "?target=" + target : ""}`, {});
  const p = view.data;
  profileEdit = { id, rev: view.rev, target: p.rev };
  const old = p.rev !== view.rev;
  const picture = p.kind === "图片";
  const body = `<div class="form" id="sampleEdit">
    ${old ? sub("这是旧版，恢复后将新增一个版本。") : ""}
    <fieldset class="form" ${old ? "disabled" : ""}>
    ${field("参考名称", "originalName", p.name)}
    <div class="styleFields">${picture ? "" : stylePick("文字类型", "originalKind", ["文章", "标题", "笔记"], p.kind)}${stylePick("适用平台", "originalPlatform", ["通用", "微信", "小红书"], p.platform)}</div>
    ${picture ? (p.preview ? `<img class="sampleImage" alt="原创参考缩略图" src="${p.preview}">` : blank("原始文件已不可用")) : field("原创内容", "originalText", p.content, "area")}
    ${checkOption("originalEnabled", "参与风格统计", p.enabled)}
    </fieldset>
    ${
      picture
        ? `<div class="swatchLine">${p.prefs.配色.map((c) => colorDot(c) + esc(c)).join("")}</div>`
        : sub(
            Object.entries(p.prefs)
              .map(([k, v]) => k + " " + (typeof v === "boolean" ? (v ? "是" : "否") : v))
              .join("　"),
          )
    }
    <div class="actions">${old ? btn("恢复这一版", "restoreSample", "primary") + btn("回到当前参考", "sample:" + id) : btn("保存参考", "saveSample", "primary")}</div>
    ${styleHistory(view.history, "sample:" + id + ":", view.rev, p.rev)}
  </div>`;
  show(`${p.kind}参考 · v${p.rev}`, panel("", body));
  profileEdit.saved = JSON.stringify(sampleInput());
}
async function saveSample(restore = false) {
  const edit = profileEdit;
  const data = await api(
    "style/sample/" + edit.id + (restore ? "/restore" : ""),
    restore ? { rev: edit.rev, target: edit.target } : sampleInput(),
  );
  await refreshSamples(styleListPage);
  await editSample(edit.id);
  toast(data.message);
}
function ruleInputs() {
  return {
    title: $("#prefTitle").value,
    length: $("#prefLength").value,
    paragraph: $("#prefBlock").value,
    theme: $("#prefTheme").value,
    accent: $("#useAccent").checked ? $("#prefAccent").value : "",
    stats: $("#prefStats").checked,
    guide: $("#prefGuide").value,
  };
}
async function preferences(platform, target) {
  const view = await api(`style/rules/${platform}/detail${target !== undefined ? "?target=" + target : ""}`, {});
  const active = view.view ?? view.current,
    choices = active.choices,
    stats = view.stats;
  const rev = view.current.rev,
    old = rev !== active.rev;
  ruleEdit = { platform, rev, target: active.rev };
  const perf = `<div class="insightStats">${[
    ["文字参考", stats.samples + " 份"],
    ["问句标题", stats.questions + " / " + stats.titles],
    ["典型段长", stats.block ? stats.block + " 字" : "暂无"],
    ["典型句长", stats.sentence ? stats.sentence + " 字" : "暂无"],
  ]
    .map(([k, v]) => `<div>${sub(k)}<b>${v}</b></div>`)
    .join("")}</div>`;
  const palette = stats.palette
    .map(
      (c) =>
        `<button data-do="useAccent:${c}" type="button" class="sampleColor" title="采用参考色 ${c}">${colorDot(c)}${c}</button>`,
    )
    .join("");
  const fields = `<div class="form">
    <fieldset class="form" ${old ? "disabled" : ""}>
    <div class="styleFields">${stylePick("推荐标题", "prefTitle", ["保持推荐", "跟随参考", "问句优先", "陈述优先"], choices.title)}
    ${stylePick("标题长度", "prefLength", ["保持推荐", "跟随参考", "短标题", "信息充分"], choices.length)}</div>
    ${stylePick("段落节奏", "prefBlock", ["保持原段", "跟随参考", "短段落", "一句一段"], choices.paragraph)}
    ${sub("从五个标题中选择。跟随参考至少需要 3 个标题或 2 份正文。分段仅增加换行，保留消息句和引用。")}
    ${stylePick("默认配图主题", "prefTheme", ["薄荷", "晴空", "米白", "深蓝"], choices.theme)}
    <div class="actions">${checkOption("useAccent", "指定强调色", !!choices.accent)}<input type="color" aria-label="强调色" id="prefAccent" value="${esc(choices.accent || "#177b7e")}"></div>
    ${palette ? `<div>${sub("从近期参考图取色")}<div class="actions">${palette}</div></div>` : ""}
    <label><span>写作模型偏好 · 可选</span><textarea id="prefGuide" maxlength="480" placeholder="例如，用日常对话的口吻解释术语">${esc(choices.guide)}</textarea></label>
    ${checkOption("prefStats", "允许写作模型使用汇总统计", choices.stats)}
    ${sub("启用写作模型后，上方文字偏好将随稿件发送。不要填写密钥或私人经历。原始参考不发给模型。")}
    </fieldset>
    ${styleHistory(view.history, "preferences:" + platform + ":", rev, active.rev, true)}</div>`;
  show(
    `${profilePlatform(platform)}偏好 · v${active.rev}${old ? " · 历史版本" : ""}`,
    panel("", perf + sub("统计最近 20 份已启用的本平台和通用文字参考。标题和段落的中位数按每份参考分别计算。")) +
      `<div class="cols" id="ruleEditor"><div>${panel("写作和配图", fields)}</div><div>${panel("本地试排", `<div id="prefResult" aria-live="polite">${sub("准备预览…")}</div>`)}</div></div>
    <div class="styleToolbar actions">${
      btn("刷新试排", "stylePreview") +
      (old
        ? btn("恢复这一版", "ruleRestore", "primary") + btn("回到当前", "preferences:" + platform, "link")
        : btn("保存偏好", "ruleSave", "primary"))
    }
    ${sub(old ? "恢复会创建新版本" : "仅用于新稿，试排不调用模型")}</div>`,
  );
  ruleEdit.saved = JSON.stringify(ruleInputs());
  const mark = () => {
    if ($("#prefChange")) $("#prefChange").hidden = false;
  };
  $("#ruleEditor").addEventListener("input", (e) => {
    if (e.target.id === "prefAccent") $("#useAccent").checked = true;
    mark();
  });
  await previewRules();
}
async function previewRules() {
  const current = ruleEdit,
    choices = ruleInputs();
  const sample = await api("style/rules/" + current.platform + "/preview", { rev: current.rev, choices });
  if (current !== ruleEdit || !$("#prefResult") || JSON.stringify(ruleInputs()) !== JSON.stringify(choices))
    return;
  const a = sample.applied;
  $("#prefResult").innerHTML = `
   <div class="previewCard">
     <div id="prefChange" hidden>${tag("选项有变化，请刷新试排", "orange")}</div>
     ${sub("示例 · 用两份店规解释上下文窗口")}
     <img src="${sample.preview}" alt="当前偏好下的示例封面">
     <h3>${esc(sample.example.title)}</h3>
     ${a.title_changed ? sub("原推荐　" + sample.original.title) : ""}
     <div class="sub">${tag(a.title)}${tag(a.paragraph, "green")}${tag(a.theme)}${a.splits ? tag("多分 " + a.splits + " 段") : ""}</div>
     ${a.match.map(sub).join("")}
     <div class="sampleBody">${esc(sample.example.body)}</div>
     ${
       sample.aggregate.length
         ? sub(
             "模型可用统计　" +
               Object.entries(sample.aggregate[0])
                 .map(([k, v]) => k + " " + v)
                 .join("，"),
           )
         : sub("模型未使用统计")
     }
   </div>`;
}
async function saveRules(restore = false) {
  const { platform, rev, target } = ruleEdit;
  const saved = await api(
    "style/rules/" + platform + (restore ? "/restore" : ""),
    restore ? { rev, target } : { rev, choices: ruleInputs() },
  );
  await preferences(platform);
  toast(saved.message);
}
