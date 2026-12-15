"use strict";
const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v).replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const labels = {
  insufficient: "信息不足",
  tie: "综合评分并列",
  blocked: "首选方案存在阻碍",
  unanimous: "本轮首选一致",
  disputed: "仍有分歧",
  fragile: "首选一致，权重敏感",
  missing_sources: "材料引用不足",
  unstable: "首选尚未稳定",
};
let current;
const content = $("content");
function error(e) {
  $("error").textContent = e.message || String(e);
  $("error").hidden = false;
}
async function api(action, args = {}) {
  $("error").hidden = true;
  const res = await fetch("/" + action, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(args),
  });
  if (!res.ok) throw new Error((await res.json()).error || "请求失败");
  return res.json();
}
function bind(id, fn) {
  $(id).onclick = async () => {
    try {
      await fn();
    } catch (e) {
      error(e);
    }
  };
}
async function recent() {
  const rows = await api("list");
  $("recent").innerHTML = rows
    .map(
      (r, i) =>
        '<button id="s' +
        i +
        '" class="' +
        (r.id === current?.id ? "selected" : "") +
        '">' +
        (r.stop ? "✓ " : "○ ") +
        esc(r.topic) +
        "</button>",
    )
    .join("");
  rows.forEach((r, i) =>
    bind("s" + i, async () => render(await api("get", { id: r.id }))),
  );
}
function save(data, ext) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([data], { type: "text/plain;charset=utf-8" }),
  );
  a.download = "decision-" + current.id.slice(0, 8) + "." + ext;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function pairs(obj) {
  return Object.entries(obj)
    .map(([k, v]) => k + " = " + v)
    .join("\n");
}
function lines(id) {
  return $(id)
    .value.split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
}
function mapping(id, numbers = false) {
  const result = Object.create(null);
  for (const line of lines(id)) {
    const i = line.indexOf("="),
      k = line.slice(0, i).trim(),
      v = line.slice(i + 1).trim();
    if (i < 1 || !v || Object.hasOwn(result, k))
      throw new Error("请检查键值格式或重复名称：" + line);
    result[k] = numbers ? Number(v) : v;
  }
  return result;
}
function area(id, label, value = "", rows = 2) {
  return (
    "<label>" +
    label +
    '<textarea id="' +
    id +
    '" rows="' +
    rows +
    '">' +
    esc(value) +
    "</textarea></label>"
  );
}
async function create(name) {
  const c = name
    ? await api("example", { name })
    : {
        topic: "",
        context: "",
        options: [],
        criteria: { 预期收益: 4, 可行性: 3, 风险可控性: 3 },
        roles: {
          执行负责人: "检查依赖条件与落地成本",
          反方审查: "寻找最强反例",
          使用者代表: "评估实际收益与隐性代价",
        },
      };
  current = null;
  $("crumb").textContent = "决策工作台 / 新建";
  content.innerHTML = `<h1>今天要决定什么？</h1>
  <p class="muted">各角色先独立判断，再回应彼此的质疑。你可以手动填写，也可以把任务发给不同的 AI。</p>
  <div><button id="launch">填入产品发布示例</button><button id="story">填入动画分镜示例</button></div>
  <section><label>决策问题<input id="topic" placeholder="例如，新版编辑器该如何发布？" value="${esc(c.topic)}"></label>
  ${area("context", "背景与约束 <small>可选</small>", c.context)}
  <div class="grid">${area("options", "备选方案 <small>每行一个，至少两个</small>", c.options.join("\n"), 3)}
  ${area("criteria", "评价标准 = 权重 <small>越高越好</small>", pairs(c.criteria), 3)}</div>
  ${area("roles", "角色 = 职责 <small>每行一位评审</small>", pairs(c.roles), 3)}
  ${area("evidence", "材料编号 = 内容 <small>可选，每行一条</small>", pairs(c.evidence || {}))}
  <label><input id="require" type="checkbox">评分者须引用材料才能形成共同建议，解除异议时也须引用</label>
  <div class="row"><label>权重相对扰动 ± %<input id="weight" type="number" min="0" max="99" value="10"></label><label>最多轮数<input id="rounds" type="number" min="2" max="8" value="${c.rounds ?? 3}"></label>
  <button id="start" class="primary">创建决策 →</button></div></section>`;
  bind("launch", () => create("launch"));
  bind("story", () => create("storyboard"));
  bind("start", async () =>
    render(
      await api("new", {
        config: {
          topic: $("topic").value,
          context: $("context").value,
          options: lines("options"),
          criteria: mapping("criteria", true),
          roles: mapping("roles"),
          evidence: mapping("evidence"),
          rounds: +$("rounds").value,
          weight_pct: $("weight").valueAsNumber,
          require_sources: $("require").checked,
        },
      }),
    ),
  );
  await recent();
}
function roundView(r, c) {
  const t = r.ranking
    .map(
      (x) =>
        `<tr><td>${esc(x.option)}</td><td><strong>${x.score.toFixed(3)}</strong></td><td>${x.first}</td>${Object.values(
          x.criteria,
        )
          .map((n) => "<td>" + n + "</td>")
          .join("")}</tr>`,
    )
    .join("");
  const votes = Object.entries(r.votes)
    .map(
      ([
        role,
        v,
      ]) => `<details><summary>${esc(role)}　<span class="pill">${esc(r.preferences[role]?.join(" / ") || "弃权")}</span></summary>
    <p>${esc(v.reason)}</p><blockquote>质疑　${esc(v.challenge)}</blockquote>
    ${v.reply ? "<p>回应　" + esc(v.reply) + "</p>" : ""}
    <p>下一步　${esc(v.next_step)}</p>
    <small>材料　${esc(v.sources.join("、") || "未引用")}</small></details>`,
    )
    .join("");
  return `<section><h2>第 ${r.number} 轮　<span class="pill">${labels[r.outcome]}</span></h2>
  ${
    t
      ? `<div class="scroll"><table><thead><tr><th>备选方案</th><th>综合分</th><th>首选票</th>${Object.keys(
          c.criteria,
        )
          .map((k) => "<th>" + esc(k) + "</th>")
          .join("")}</tr></thead><tbody>${t}</tbody></table></div>`
      : "全员弃权"
  }
  ${r.notes?.map((note) => "<p>" + esc(note) + "</p>").join("") || ""}
  ${r.checks?.pairs?.length ? `<details><summary>两两对决 · 前者胜 / 后者胜 / 平票</summary>${r.checks.pairs.map((x) => `<p>${esc(x.a)} vs ${esc(x.b)}　${x.left} / ${x.right} / ${x.tied}</p>`).join("")}</details>` : ""}
  ${r.checks ? "" : r.blocks.map((b) => "<blockquote>" + esc(b.role) + " · " + esc(b.option) + "　" + esc(b.reason) + "</blockquote>").join("")}
  ${Object.entries(r.sensitivity || {})
    .map(
      ([k, opts]) =>
        '<p class="muted">若去掉「' +
        esc(k) +
        "」，得分领先的方案变为 " +
        esc(opts.join(" / ")) +
        "。</p>",
    )
    .join("")}
  ${votes}</section>`;
}
async function render(view) {
  current = view;
  const c = view.config,
    end = view.history.at(-1);
  $("crumb").textContent = "决策工作台 / " + view.id.slice(0, 8);
  content.innerHTML = `<h1>${esc(c.topic)}</h1><p class="muted">${esc(c.context)}</p>
  <div class="row"><div>${Object.entries(c.criteria)
    .map(([k, w]) => '<span class="pill">' + esc(k) + " × " + w + "</span>")
    .join("")}</div>
  <div><button id="md">导出 Markdown</button><button id="json">导出 JSON</button></div></div>
  ${
    view.stop
      ? `<div class="notice ${view.recommendation ? "good" : ""}"><strong>${view.recommendation ? "共同建议 · " + esc(view.recommendation) : "交由决策人判断 · " + labels[end.outcome]}</strong>
  ${view.recommendation ? "连续两轮所有角色的唯一首选相同，且该方案没有待处理的执行阻碍。" : { conditional: "连续两轮对权重敏感，请先确认取舍。", stalled: "连续三轮没有变化，已停止重复评审。" }[view.stop] || "已跑完预定轮次，未形成稳定一致意见。"}</div>`
      : ""
  }
  ${view.rules_version === 1 ? "<p>旧版记录，未按新版规则重算。</p>" : ""}
  <details><summary>角色、材料和会话 ID</summary><p>${esc(pairs(c.roles))}</p><p>${esc(pairs(c.evidence))}</p><code>${view.id}</code></details>
  <div id="active"></div>
  ${
    view.changes.length
      ? `<section><h2>首选变化</h2>${view.changes
          .map(
            (x) =>
              `<p><span class="pill">第 ${x.round} 轮 · ${esc(x.role)}</span> ${esc(x.before?.join(" / ") || "弃权")} → <strong>${esc(x.after?.join(" / ") || "弃权")}</strong>　${esc(x.reply)}</p>`,
          )
          .join("")}</section>`
      : ""
  }
  <p class="muted">综合分为角色等权的加权评分，满分 5 分。弃权不计分，首选票只计唯一首选。评分不代表事实可信度。</p>
  ${[...view.history]
    .reverse()
    .map((r) => roundView(r, c))
    .join("")}`;
  bind("md", async () => save(await api("report", { id: view.id }), "md"));
  bind("json", () => save(JSON.stringify(view, null, 2), "json"));
  if (view.decision) {
    $("active").innerHTML =
      `<section><h2>人工裁定 · ${esc(view.decision.option || "暂缓")}</h2><p>${esc(view.decision.reason)}</p><small>${esc(view.decision.time)}</small></section>`;
  } else if (view.stop) {
    $("active").innerHTML = `<details><summary>记录我的最终决定</summary>
    <p class="muted">独立保留原始评审结果。裁定只能提交一次，不会自动执行任何方案。</p>
    <label>选择方案<select id="choice"><option value="">暂缓</option>${c.options.map((o) => "<option>" + esc(o) + "</option>").join("")}</select></label>
    ${area("why", "裁定理由与执行条件")}<button class="primary" id="decide">保存裁定</button></details>`;
    bind("decide", async () =>
      render(
        await api("decide", {
          id: view.id,
          option: $("choice").value || null,
          reason: $("why").value,
        }),
      ),
    );
  } else {
    $("active").innerHTML =
      `<section><h2>第 ${view.round} / ${c.rounds} 轮 · 等待 ${view.waiting.length} 位评审</h2>
    <p class="muted">本轮意见全部提交后统一公开。${view.round > 1 ? "下方可查看上一轮质疑。" : ""}</p>
    <label>当前角色<select id="role">${view.waiting.map((r) => "<option>" + esc(r) + "</option>").join("")}</select></label>
    <div id="form"></div></section>`;
    $("role").onchange = () => form(view).catch(error);
    await form(view);
  }
  await recent();
  window.scrollTo(0, 0);
}
async function form(view) {
  const role = $("role").value,
    c = view.config,
    keys = Object.keys(c.criteria);
  $("form").textContent = "正在加载角色任务…";
  const task = await api("task", { id: view.id, role });
  if (current !== view || $("role").value !== role) return;
  const owned = task.input.open_issues.filter((b) => b.role === role);
  $("form").innerHTML = `<p>${esc(c.roles[role])}</p>
  ${task.input.focus.map((s) => "<blockquote>" + esc(s) + "</blockquote>").join("")}
    <details><summary>交给外部 AI 评审</summary>
    <p>复制下方任务到单独的会话，将返回的 JSON 粘贴到此处。提交前请检查材料是否适合分享。</p>
    <pre id="prompt">${esc(task.system + "\n" + JSON.stringify(task.input, null, 2))}</pre>
    <button id="copy">复制任务</button>${area("external", "粘贴回复 JSON")}
    <button id="import" class="primary">提交外部意见</button></details>
    <h3>手动评审</h3><div class="scroll"><table><thead><tr><th>方案</th>${keys.map((k) => "<th>" + esc(k) + "</th>").join("")}</tr></thead><tbody>
    ${c.options.map((o, i) => "<tr><td>" + esc(o) + "</td>" + keys.map((k, j) => '<td><select aria-label="' + esc(o + " " + k) + '" id="s-' + i + "-" + j + '"><option value="">—</option>' + [1, 2, 3, 4, 5].map((x) => "<option>" + x + "</option>").join("") + "</select></td>").join("") + "</tr>").join("")}</tbody></table></div>
    <label><input id="abstain" type="checkbox">信息不足，本轮弃权</label>
    ${area("reason", "判断依据")}${area("challenge", "首选方案面临的最强质疑")}
    ${view.round > 1 ? area("reply", "回应上轮质疑，说明改判或维持的原因") : ""}
    ${area("step", "下一步核查")}${area("blocks", "受阻方案 = 原因 <small>可选，每行一项</small>")}
    ${owned.map((b, i) => area("resolve" + i, esc("解除 " + b.id + " · " + b.option + " 的理由（留空则保留）"))).join("")}
    <label>材料编号 <small>${c.require_sources ? "要求引用" : "可选"}，用逗号分隔</small><input id="sources" placeholder="${esc(Object.keys(c.evidence).join(", "))}"></label>
    <button class="primary" id="submit">提交本轮意见</button>`;
  const send = async (response) =>
    render(
      await api("submit", { id: view.id, role, round: view.round, response }),
    );
  bind("copy", async () => {
    await navigator.clipboard.writeText($("prompt").textContent);
    $("copy").textContent = "已复制";
  });
  bind("import", () =>
    send(
      JSON.parse(
        $("external")
          .value.trim()
          .replace(/^```(?:json)?\s*|\s*```$/gi, ""),
      ),
    ),
  );
  bind("submit", () =>
    send({
      scores: $("abstain").checked
        ? null
        : Object.fromEntries(
            c.options.map((o, i) => [
              o,
              Object.fromEntries(
                keys.map((k, j) => [k, +$("s-" + i + "-" + j).value]),
              ),
            ]),
          ),
      reason: $("reason").value,
      challenge: $("challenge").value,
      reply: $("reply")?.value || "",
      next_step: $("step").value,
      blocks: mapping("blocks"),
      resolutions: Object.fromEntries(
        owned
          .map((b, i) => [b.id, $("resolve" + i).value.trim()])
          .filter(([, v]) => v),
      ),
      sources: $("sources")
        .value.split(/[,，]/)
        .map((x) => x.trim())
        .filter(Boolean),
    }),
  );
}
bind("new", () => create());
bind("refresh", async () =>
  current ? render(await api("get", { id: current.id })) : recent(),
);
bind("demo", async () => render(await api("demo")));
create().catch(error);
