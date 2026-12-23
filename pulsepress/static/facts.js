/* Fact notes are private to this workspace. No user-supplied URL is fetched here. */
function factHeader(facts) {
  const count = facts.pending;
  return `<div class="spread factshortcut"><div>${tag(count ? count + " 项待核对" : "人工复核", count ? "orange" : "blue")} <span class="muted">${esc(facts.source.status)}</span></div>${btn("查看事实核对", "facts", "link")}</div>`;
}

function factRows(data) {
  const editable = data.article.state === "待审核",
    facts = data.facts,
    history = facts.history;
  const entries = facts.items
    .map((it, i) => {
      const note = it.decision,
        style = it.pending ? "orange" : note ? "green" : "blue",
        label = note?.outcome || (it.required ? "待核对" : "请复核");
      const locate =
        it.location.startsWith("正文") && data.article.body.includes(it.excerpt)
          ? btn("定位原句", "factLocate:" + i, "link")
          : "";
      return `<article id="fact-${i}" class="factitem${it.pending ? " pending" : ""}">
       <div class="spread"><div>${tag(label, style)} <b>${esc(it.label)}</b>　<small class="muted">${esc(it.location)}</small></div>
       ${locate}${editable && it.key !== "overflow" ? btn(note ? "补充意见" : "记录意见", "factEdit:" + i, "link") : ""}</div>
       <p class="quote">${esc(it.excerpt)}</p>${sub(it.why)}${it.key === "source" ? releaseQuote(data.generation?.context?.change) : ""}
       ${note ? `<div class="factnote">${esc(note.reason)} ${note.link ? link("我的佐证", note.link) : ""}</div>` : ""}
       ${it.objection ? `<div class="factnote">v${it.objection.rev} 的存疑意见仍待处理 · ${esc(it.objection.reason)}</div>` : ""}
       <div class="factslot"></div></article>`;
    })
    .join("");
  const audit = history
    .map((n) =>
      row(
        tag(n.outcome, n.outcome === "存疑" || n.outcome === "退回" ? "orange" : "green") +
          ` <b>v${n.rev} · ${esc(n.label)}</b><small class="muted">　${esc(n.location)} · ${stamp(n.created)}</small>` +
          (n.excerpt ? sub(n.excerpt) : "") +
          (n.reason ? `<p>${esc(n.reason)}</p>` : "") +
          (n.link ? link("查看佐证", n.link) : ""),
      ),
    )
    .join("");
  return `<div id="factBoard">${sub("只检查已保存的 v" + facts.rev + "。程序提醒可能遗漏或误判。请打开原始资料逐项确认，核对备注仅供内部使用。")}
    <div class="factsummary"><strong>${esc(facts.source.status)}</strong>${sub([facts.source.attribution, facts.source.scope].filter(Boolean).join(" · "))}
    ${facts.source.versions ? sub("版本对照 · " + facts.source.versions) : ""}${sub(facts.source.pending)}</div>${comparisonPanel(facts.source.comparisons)}${entries}
    ${audit ? `<details id="factHistory"><summary>最近核对记录 · ${history.length} 条</summary>${audit}</details>` : ""}</div>`;
}

function factLinks(data) {
  return data.note.evidence
    .map(
      (ref, i) => `<details class="reference" ${i === 0 ? "open" : ""}>
    <summary>${tag(ref.channel || "旧记录", "blue")} <b>${esc(ref.name)}</b> · ${esc(ref.status)}</summary>
    ${sub([ref.owner, ref.checked ? "核对时间 " + longDate(ref.checked) : ref.published?.slice(0, 10) || (ref.time_hint && ref.time_label ? ref.time_label + " " + longDate(ref.time_hint) : "原始时间未知"), ref.version].filter(Boolean).join(" · "))}
    ${ref.byline ? sub("署名 · " + ref.byline) : ""}${ref.doi ? sub("DOI · " + ref.doi) : ""}${ref.scope ? sub("抽样范围 · " + ref.scope) : ""}
    ${link(ref.title || "打开来源", ref.url)}${languagePair(ref)}
    ${ref.excerpt ? sub(ref.excerpt) : ""}
    ${ref.via && ref.via !== ref.url ? link("收录页面", ref.via) : ""}
    </details>`,
    )
    .join("");
}

function goFacts() {
  const target = $("#factBoard .pending") || $("#factBoard")?.closest(".panel");
  target?.scrollIntoView({ block: "start" });
}

function factFormOpen() {
  return modal.open && !!$("#factReason");
}

function editFact(i) {
  if (i !== "cancel" && dirty()) return toast("请先保存正文，再核对这个版本");
  if (factFormOpen() && !confirm("关闭未记录的核对意见？")) return;
  $$(".factslot").forEach((x) => x.replaceChildren());
  if (i === "cancel") return;
  const it = editing.facts.items[+i],
    slot = $("#fact-" + i + " .factslot");
  slot.innerHTML = `<div class="form factform">
    ${field("核对依据或存疑原因 · 至少四个字符", "factReason", it.decision?.reason || "", "area")}
    ${field("公开佐证链接 · 可选，仅保存到本机", "factLink", it.decision?.link || "", "url")}
    <div class="actions">${editing.note.evidence.map((r, n) => btn("引用 " + r.name, "useRef:" + n, "link")).join("")}</div>
    ${sub("请写明你核对到的事实和限制。未找到依据可以先存疑，再修改正文。记录会撤销该版本的整篇确认。")}
    <div class="actions">${btn("已核对此项", "factMark:" + i + ":已核对", "primary")}${btn("标为存疑", "factMark:" + i + ":存疑")}${btn("取消", "factEdit:cancel", "link")}</div>
  </div>`;
  $("#factReason").maxLength = 400;
  $("#factLink").maxLength = 1800;
  $("#factReason").focus({ preventScroll: true });
  slot.scrollIntoView({ block: "center" });
}

async function markFact(i, outcome) {
  if (dirty()) return toast("正文有修改，请先取消核对并保存正文");
  const reason = $("#factReason").value.trim(),
    it = editing.facts.items[+i],
    a = editing.article;
  if (reason.length < 4) return toast("请填写至少四个字符的核对说明");
  await changed(
    "article/" + a.id + "/facts",
    {
      key: it.key,
      rev: a.rev,
      outcome,
      reason,
      link: $("#factLink").value.trim(),
      last: it.decision?.id || 0,
    },
    a.id,
  );
  $("#fact-" + i)?.scrollIntoView({ block: "center" });
}

function showClaim(i) {
  const part = editing.facts.items[+i],
    body = $("#body");
  if ($("#rich") && !$("#rich").hidden) rich();
  const row = Number(part.location.match(/第 (\d+) 行/)?.[1] || 1);
  const lines = body.value.split("\n").slice(0, row - 1);
  const offset = row === 1 ? 0 : lines.join("\n").length + 1;
  const start = body.value.indexOf(part.excerpt, offset);
  if (start < 0) return toast("这句已改动，保存后重新定位");
  body.scrollIntoView({ block: "center" });
  body.focus({ preventScroll: true });
  body.setSelectionRange(start, start + part.excerpt.length);
  // A focus jump to a textarea may leave the selection below the visible text.
  const mirror = document.createElement("div");
  const style = getComputedStyle(body);
  for (const name of [
    "font",
    "lineHeight",
    "width",
    "padding",
    "boxSizing",
    "wordBreak",
    "letterSpacing",
    "border",
  ])
    mirror.style[name] = style[name];
  Object.assign(mirror.style, {
    position: "fixed",
    top: "0",
    left: "0",
    visibility: "hidden",
    whiteSpace: "pre-wrap",
    overflowWrap: "anywhere",
  });
  mirror.textContent = body.value.slice(0, start) + "|";
  document.body.append(mirror);
  body.scrollTop = Math.max(0, mirror.offsetHeight - body.clientHeight / 2);
  mirror.remove();
}
