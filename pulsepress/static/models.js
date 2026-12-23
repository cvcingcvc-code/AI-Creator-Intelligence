/* Credentials stay in the service environment. Only named, pre-approved models are selectable. */
const modelRole = (role) => S.model_status.roles.find((r) => r.role === role);
function modelSection() {
  const state = S.model_status,
    u = state.usage;
  return panel(
    "模型连接",
    `<div class="sub">${tag("付费接口 " + (state.paid ? "已开" : "已关"), state.paid ? "orange" : "green")}${tag("本机推理 " + (state.local ? "已开" : "已关"))}</div>` +
      sub(
        "今日 " +
          u.requests +
          " 次模型请求 · " +
          u.tokens +
          " Token · 预估 $" +
          u.cost.toFixed(5) +
          "（含保留预算）",
      ) +
      state.roles
        .map((info) => {
          const slot = info.slots.find((v) => v.slot === info.slot);
          const check = info.last,
            call = info.last_call;
          const activity = call
            ? "最近调用 " +
              stamp(call.created) +
              " · " +
              (call.outcome === "success" ? "成功" : call.outcome === "pending" ? "已预留" : call.error)
            : "尚无调用记录";
          let label = slot?.configured
            ? slot.provider + " / " + (slot.model || "未指定型号")
            : info.slot === "disabled"
              ? "角色已停用"
              : "使用本地规则";
          return (
            `<div class="item modelrow"><div class="spread"><b>${esc(info.title)}</b>${btn("设置与检测", "model:" + info.role, "link")}</div>
       <div class="sub">${tag(info.ready ? "可请求" : info.slot === "disabled" ? "已停用" : "本地降级", info.ready ? "green" : "blue")}${esc(label)}</div>` +
            (slot?.configured
              ? sub(info.blocked || slot.host) +
                sub(
                  check
                    ? longDate(check.created) + " · " + check.state + " · " + activity
                    : "未检测目录 · " + activity,
                )
              : "") +
            "</div>"
          );
        })
        .join(""),
    btn("配置说明", "modelHelp", "link"),
  );
}
function modelChoices(role) {
  const info = modelRole(role);
  const values = info.slots.flatMap((s) =>
    s.errors.length ? [] : s.allowed.map((m) => ({ slot: s.slot, model: m, provider: s.provider, host: s.host })),
  );
  values.push({ slot: "disabled", model: "", provider: "", host: "" });
  return values;
}
function modelDialog(role) {
  const info = modelRole(role),
    values = modelChoices(role);
  const current = values.findIndex((v) => v.slot === info.slot && v.model === info.model);
  const setup = info.slots
    .map((s) => {
      const price =
        s.provider === "local"
          ? "本机运行"
          : s.rate
            ? "计费上限 $" + s.rate + (role === "IMAGE" ? " / 张" : " / 百万 Token")
            : "价格未设置";
      const name = (s.slot === "alternate" ? "备用" : "主配置") + " · " + s.provider;
      return row(
        "<b>" +
          esc(name) +
          "</b>" +
          sub(s.host || "服务端未设置地址") +
          sub(s.errors.length ? s.errors.join("，") : s.allowed.join("、") + " · " + price),
      );
    })
    .join("");
  const choices = optionsFor(
    "modelChoice",
    "允许的型号",
    values.map((v, i) => [
      i,
      v.model ? (v.slot === "alternate" ? "备用" : "主配置") + " · " + v.provider + " / " + v.model : "停用该角色",
    ]),
    Math.max(0, current),
  );
  const last = info.last;
  const localTest =
    info.ready &&
    info.slots.some((s) => s.slot === info.slot && s.provider === "local") &&
    ["TEXT", "REVIEW"].includes(role);
  show(
    info.title + " · 模型设置",
    panel(
      "服务端配置组",
      setup + sub("密钥由服务端读取。切换只影响后续请求，主配置失败时不会自动尝试另一家收费服务。"),
      btn("配置说明", "modelHelp", "link"),
    ) +
      panel(
        "当前角色",
        sub(info.blocked || "已满足调用条件，需实际请求确认") +
          `<div class="form">${choices}<div class="actions">${btn("保存选择", "modelSelect:" + role, "primary")}${values.length > 1 ? btn("检测所选目录", "modelProbe:" + role, "", "refresh") : ""}
    ${localTest ? btn("测试当前本地模型", "modelTrial:" + role) : ""}</div></div>` +
          sub(
            "目录检测仅向所选服务发送鉴权 GET /models，不发送稿件或生成请求。目标可见也不代表有该角色的调用权限。",
          ) +
          `<div id="probeResult" role="status">${last ? probeResult(last) : ""}</div>`,
      ) +
      (localTest ? exercisePanel(role) : ""),
  );
}
function exercisePanel(role) {
  const writing = role === "TEXT";
  const count = writing ? 2 : 4;
  const about = writing
    ? "用提问、带数字的假设场景各做一次润色，检查措辞、条件和数字能否保留。通过规则检查仍需人工通读。"
    : "把资料未提到的销量断言分别放到开头、中间、结尾，最后拿掉，检查模型能否定位并避免误报。";
  return panel(
    "本机任务测试",
    sub(about) +
      sub(`只用固定测试题，最多 ${count} 次请求，计入 Token 用量。关闭弹窗可停止后续题目。结果只代表本次样本。`) +
      `<div id="exerciseResult" role="status"></div>`,
    btn(`开始 ${count} 题`, "modelExercise:" + role, "", "play"),
  );
}
async function modelExercise(role, choice) {
  const current = modelRole(role),
    dest = $("#exerciseResult");
  if (!dest || choice.provider !== "local" || choice.slot !== current.slot || choice.model !== current.model)
    throw Error("请先保存当前本机型号");
  if (dest.dataset.running === "yes") return;
  dest.dataset.running = "yes";
  const results = [],
    total = role === "TEXT" ? 2 : 4;
  function paint(progress) {
    const complete = results.filter((r) => r.trace.state === "成功");
    const hits = results.filter((r) => r.match).length;
    dest.innerHTML =
      row(
        "<b>" +
          esc(progress) +
          "</b>" +
          sub(`请求成功 ${complete.length} · 符合预期 ${hits} 题 · 未执行 ${total - results.length}`),
      ) +
      results
        .map((r) =>
          row(
            "<strong>" +
              esc(r.name) +
              "</strong>" +
              sub(`预期 ${r.expected} · 实际 ${r.observed}`) +
              sub(callLineText(r.trace)),
            tag(r.match ? "符合" : "待检查", r.match ? "green" : "orange"),
          ),
        )
        .join("");
  }
  function callLineText(t) {
    return [t.model, t.state, t.tokens ? t.tokens + " Token" : "", t.usage ? "调用 #" + t.usage : ""]
      .filter(Boolean)
      .join(" · ");
  }
  try {
    for (let index = 0; index < total; index++) {
      if (!modal.open || !dest.isConnected) return;
      paint(`正在测试 ${index + 1}/${total}`);
      const result = await api("models/" + role + "/exercise", { index, model: choice.model, slot: choice.slot });
      results.push(result);
      if (result.trace.state !== "成功") {
        paint("已停止，检查用量和服务状态");
        return;
      }
    }
    paint("本轮测试完成");
  } catch (error) {
    paint("测试中断");
    throw error;
  } finally {
    delete dest.dataset.running;
    S.model_status = await api("models");
    if ($("#modelSection")) $("#modelSection").innerHTML = modelSection();
  }
}
function probeResult(v) {
  return row(
    tag(v.state, v.state === "目录可见" ? "green" : "orange") +
      " " +
      esc(v.model) +
      sub(
        longDate(v.created) +
          " · " +
          v.host +
          " · " +
          (v.status_code ? "HTTP " + v.status_code + " · " : "") +
          v.ms +
          " ms",
      ) +
      sub(v.detail) +
      (v.matches?.length ? sub("允许清单中可见 · " + v.matches.join("、")) : ""),
  );
}
function modelHelp() {
  show(
    "服务端模型配置",
    panel(
      "首次接入",
      sub(
        "在 pulsepress 目录复制 .env.example 为 .env。选择供应商和型号，把自己的密钥写在本地文件，保存并重启服务。请勿把 .env 提交到 Git。",
      ) +
        row(
          "<b>1　选择角色与供应商</b>" +
            sub(
              "TEXT 写作、REVIEW 审核、EMBED 检索、IMAGE 图片。可选 openai、deepseek、gemini、compatible 或 local。自定义兼容端点需填写 HTTPS 基址。",
            ),
        ) +
        row(
          "<b>2　查看型号</b>" +
            sub(
              "重启后点击角色的「设置与检测」。先检测目录，目标可见后再决定是否启用。可额外配置同角色的 ALT 备用组。",
            ),
        ) +
        row(
          "<b>3　控制用量</b>" +
            sub(
              "本地服务只接受回环地址，需开启 PULSE_ENABLE_LOCAL 并设置正的每日 Token 上限。收费服务还需开通 PULSE_ENABLE_PAID、填写价格上限和每日美元预算。没有授权时请保持关闭。",
            ),
        ),
    ) +
      panel(
        "本机 Ollama 示例",
        "<pre>PULSE_ENABLE_LOCAL=1\nTEXT_PROVIDER=local\nTEXT_BASE_URL=http://127.0.0.1:11434/v1\nTEXT_MODEL=请替换为已有型号</pre>" +
          sub("服务需先在本机启动，PulsePress 不会自动安装模型或下载付费资源。"),
      ),
  );
}
async function modelAction(kind, role) {
  const choice = modelChoices(role)[Number($("#modelChoice").value)];
  if (!choice) throw Error("请选择服务端已配置的型号");
  const path = "models/" + role + "/";
  if (kind === "modelExercise") return modelExercise(role, choice);
  if (kind === "modelTrial" && (choice.slot !== modelRole(role).slot || choice.model !== modelRole(role).model))
    throw Error("请先保存当前本机型号");
  const dest = $("#probeResult");
  if (kind === "modelSelect") {
    await api(path + "select", { slot: choice.slot, model: choice.model });
    closeModal();
    toast("角色选择已保存");
  } else if (kind === "modelProbe") {
    if (choice.slot === "disabled") throw Error("请选择要检测的型号");
    const result = await api(path + "probe", { slot: choice.slot, model: choice.model });
    if (dest?.isConnected) dest.innerHTML = probeResult(result);
  } else {
    const result = await api(path + "trial", {});
    if (dest?.isConnected) dest.innerHTML = row(tag("本地测试", "green") + sub(result.body));
  }
  S.model_status = await api("models");
  if ($("#modelSection")) $("#modelSection").innerHTML = modelSection();
}
