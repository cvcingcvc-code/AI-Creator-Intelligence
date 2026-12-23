/* These views describe the saved version. Model transport success and editorial acceptance differ. */
function writingSelect(cfg) {
  return (
    optionsFor(
      "writing_mode",
      "写稿方式",
      [
        ["自动", "自动选择"],
        ["开头润色", "只润色开头"],
        ["全文改写", "全文改写"],
        ["本地专题", "只用本地专题"],
      ],
      cfg.writing_mode || "自动",
    ) +
    sub(
      "自动选择时，本机模型只改开头，其他已开启的模型可以改写正文。每份初稿至多请求一次。未配置或未通过检查就使用本地专题。审核模型单独设置。",
    )
  );
}

function callLine(info) {
  if (!info?.state) return "";
  const details = [
    info.provider,
    info.model,
    info.state === "未请求" ? info.state : "请求" + info.state,
    info.reason,
    info.scope,
    info.discarded,
  ];
  if (info.tokens)
    details.push((info.estimated ? "预估 " : "") + info.tokens + " Token", "约 $" + Number(info.cost).toFixed(5));
  if (info.reused) details.push("复用本版记录");
  return sub(details.filter(Boolean).join(" · "));
}

function releaseQuote(change) {
  if (!change) return "";
  return `<div class="releaseQuote"><b>发布页对应原句</b><p dir="auto">${esc(change.quote)}</p>${sub("回读 " + longDate(change.checked) + " · 与采集摘要一致。仍需核对条件和影响。")}</div>`;
}
function generationCard(data) {
  const g = data.generation;
  if (!g) return `<div class="muted">历史稿件 · 写作方式和当时的资料未留快照，请结合研究记录核对。</div>`;
  const ctx = g.context,
    info = g.checks;
  const current = data.article.body.includes(ctx.fact);
  const record = info.accepted ? "已采用模型建议" : info.call?.usage ? "模型返回未采用" : "未请求写作模型";
  return `<details id="originCard"><summary>${tag(g.method, info.accepted ? "green" : "blue")} <b>写作依据</b> <span class="muted">· 初稿 v${g.rev} · ${esc(ctx.signal.concept)}</span></summary>
    <div class="origininfo">
      <div class="cols"><div><b>消息原句</b> ${tag(current ? "已保存正文含此句" : "原句已改动，需核对", current ? "blue" : "orange")}
        <p class="quote">${esc(ctx.fact)}</p>
        ${releaseQuote(ctx.change)}
        ${sub(ctx.signal.basis)}${ctx.reference ? link("查看当时的出处", ctx.reference) : ""}
        ${ctx.excerpt ? "<details><summary>对照原始摘录</summary>" + sub(ctx.excerpt) + "</details>" : ""}
      </div>
      <div><b>创作记录</b>${sub("专题规则 " + g.recipe + " · " + info.mode + " · " + record)}
        ${ctx.selected_angle ? sub("手选角度 · " + longDate(ctx.selected_angle.created) + " · " + ctx.selected_angle.field + "「" + ctx.selected_angle.anchor + "」") : ""}
        ${ctx.paired_article ? sub("沿用稿件 #" + ctx.paired_article + " 的资料快照") : ""}
        ${callLine(info.call)}
        ${info.issues.length ? row("<b>保留本地稿的原因</b>" + sub(info.issues.join("、"))) : ""}
        ${ctx.style ? sub(`偏好 v${ctx.style.rev} · ${ctx.style.title} · ${ctx.style.paragraph} · ${ctx.style.theme}${ctx.style.guide ? " · 含平台措辞偏好" : ""}`) + ctx.style.match.map(sub).join("") : ""}
        ${sub("参考 " + ctx.style_count + " 份个人写作统计。消息句由程序保留，仍须核对原文。")}
      </div></div>
      ${row("<b>教学练习</b>" + sub(ctx.exercise))}
      ${row("<b>配图步骤</b>" + sub(ctx.flow.join(" → ")))}
      ${row("<b>需要讲清的局限</b>" + sub(ctx.caution))}
    </div>
  </details>`;
}
function reviewCard(data) {
  const a = data.article,
    info = data.review?.result;
  return (
    `<div class="reviewmeta">${tag(a.fact_check, a.fact_check === "已核验" ? "green" : "orange")}${callLine(info)}</div>` +
    (a.review || [])
      .map(([field, body, ok]) =>
        row(
          tag(field, ok ? "green" : "orange") + `<span class="reviewtext">${esc(body)}</span>`,
          tag(ok ? "通过" : field === "模型意见" ? "供参考" : "待查", ok ? "green" : "orange"),
        ),
      )
      .join("")
  );
}
