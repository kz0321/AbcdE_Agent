"use strict";
const $ = (id) => document.getElementById(id);
const node = (tag, text, cls) =>
  Object.assign(document.createElement(tag), {
    textContent: text || "",
    className: cls || "",
  });
let active = null,
  busy = false,
  lastCompose = -1000,
  modelReady = false,
  ready = false;
const context = [];
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function api(url, body) {
  const res = await fetch(
    url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : { cache: "no-store" },
  );
  if (!res.ok) throw Error("请求未完成（" + res.status + "），请稍后重试。");
  return res.json();
}
function lock(value) {
  busy = value;
  $("send").disabled = value || !ready;
  $("stop").hidden = !value;
  $("stop").disabled = !active;
  $("reset").disabled = value;
  $("online").disabled = value;
  $("personal").disabled = value || !modelReady;
  $("extended").disabled = value;
}
function count() {
  $("counter").textContent =
    $("q").value.length.toLocaleString() + " / 1,200 字";
}
$("q").oninput = count;
$("q").addEventListener("compositionend", () => {
  lastCompose = performance.now();
});
$("q").onkeydown = (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    if (
      !e.isComposing &&
      e.keyCode !== 229 &&
      performance.now() - lastCompose > 500 &&
      !busy
    )
      $("form").requestSubmit();
  }
};
function link(title, url) {
  const a = node("a", title + " ↗");
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
function render(section, r) {
  const urgent = r.urgency === "urgent";
  if (urgent) section.classList.add("urgent");
  section.append(
    node("h2", urgent ? "请优先联系急救" : "本次初步建议"),
    node("p", r.summary),
  );
  if (r.followup) {
    const follow = node("div", "", "follow");
    follow.append(node("h3", "请再补充"), node("p", r.followup));
    section.append(follow);
  }
  if (r.model_status) section.append(node("small", r.model_status));
  if (urgent) return;
  const refs = node("details", "", "ref");
  refs.append(node("summary", "依据与来源"), node("p", r.web_status));
  (r.claims || []).forEach((c, i) => {
    refs.append(
      node("h3", "[L" + (i + 1) + "] 古籍用语"),
      node("blockquote", "《" + c.evidence.book + "》：" + c.quote),
      link("查看古籍原文", c.evidence.source),
    );
  });
  (r.web || []).forEach((v, i) => {
    refs.append(
      node("h3", "[W" + (i + 1) + "] 现代健康资料"),
      link(v.title, v.url),
      node("p", v.excerpt),
    );
  });
  section.append(refs);
}
function clearInfo() {
  $("intro").hidden = false;
  $("history").replaceChildren();
  $("reset").hidden = true;
  $("examples").hidden = false;
  $("send").textContent = "开始咨询 ↗";
  $("trace").hidden = true;
  $("trace").open = false;
  $("events").replaceChildren();
  $("qlabel").textContent = "你的症状";
  $("state").textContent = "";
  context.length = 0;
  $("q").value = "";
  count();
  $("q").focus();
}
$("reset").onclick = clearInfo;
document.querySelectorAll("[data-example]").forEach(
  (b) =>
    (b.onclick = () => {
      $("q").value = b.dataset.example;
      count();
      $("q").focus();
    }),
);
$("stop").onclick = async () => {
  if (!active) return;
  try {
    await api("/api/runs/" + active + "/cancel", {});
    $("stop").disabled = true;
    $("state").textContent = "已请求停止";
  } catch (e) {
    $("state").textContent = e.message;
  }
};
$("form").onsubmit = async (e) => {
  e.preventDefault();
  if (busy || !ready) return;
  const text = $("q").value.trim();
  if (text.length < 2) {
    $("state").textContent = "请至少填写两个字。";
    return;
  }
  const question = [...context, text].join("\n补充：");
  if (question.length > 1200) {
    $("state").textContent =
      "本次问诊已达 1,200 字，请精简补充内容或开始新的问诊。";
    return;
  }
  const status = $("state"),
    shift = window.scrollY;
  const sec = node("section", "", "turn");
  sec.append(
    node("b", context.length ? "你的补充" : "你的主诉", "turnlabel"),
    node("p", text, "patient"),
  );
  $("history").append(sec);
  $("q").value = "";
  count();
  $("examples").hidden = true;
  $("intro").hidden = true;
  $("events").replaceChildren();
  $("trace").open = false;
  $("trace").hidden = true;
  lock(true);
  status.textContent = "正在检查危险信号";
  let finished = false;
  try {
    active = (
      await api("/api/runs", {
        question,
        mode: "consult",
        online: $("online").checked,
        personalize: $("personal").checked,
        extended: $("extended").checked,
      })
    ).id;
    $("stop").disabled = false;
    while (true) {
      const j = await api("/api/runs/" + active);
      $("events").replaceChildren(...j.events.map((v) => node("li", v.detail)));
      $("trace").hidden = !j.events.length;
      if (j.state === "done") {
        render(sec, j.result);
        context.push(text);
        finished = true;
        status.textContent = "本轮问诊已完成";
        break;
      }
      if (j.state === "failed" || j.state === "cancelled") {
        throw Error(
          j.state === "cancelled"
            ? "本轮已停止，可修改后重试。"
            : j.error || "请求未完成。",
        );
      }
      status.textContent =
        j.state === "stopping"
          ? "正在停止"
          : j.events.at(-1)?.detail || "正在处理";
      await pause(400);
    }
  } catch (err) {
    status.textContent = err.message;
    sec.remove();
    if (!$("q").value) $("q").value = text;
    count();
  } finally {
    active = null;
    lock(false);
    $("reset").hidden = !context.length;
    $("intro").hidden = !!context.length;
    $("examples").hidden = !!context.length;
    $("qlabel").textContent = context.length ? "补充本次主诉" : "你的症状";
    $("send").textContent = context.length ? "发送补充 ↗" : "开始咨询 ↗";
    if (finished && window.scrollY === shift)
      sec.scrollIntoView({ block: "nearest" });
  }
};
(async () => {
  lock(false);
  try {
    const s = await api("/api/library");
    if (!s.consultation)
      throw Error("此端口仍运行旧版服务。请使用更新后的问诊工作台。");
    modelReady = s.configured;
    ready = true;
    if (!modelReady)
      $("privacy").textContent = "当前服务未配置密钥，基础问诊仍可使用。";
    $("extLabel").hidden = !Object.keys(s.external).length;
  } catch (err) {
    $("state").textContent = err.message;
  }
  lock(false);
})();
