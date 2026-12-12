"use strict";
const $ = (id) => document.getElementById(id),
  el = (tag, text = "", cls = "") =>
    Object.assign(document.createElement(tag), {
      textContent: text,
      className: cls,
    });
const icon = (id) => {
  let svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"),
    use = document.createElementNS(svg.namespaceURI, "use");
  svg.classList.add("ic");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", "/icons.svg#" + id);
  svg.append(use);
  return svg;
};
const addButton = (text, fn) => {
  const b = el("button", text);
  b.type = "button";
  b.onclick = fn;
  return b;
};
function link(title, url) {
  try {
    const u = new URL(url);
    if (!["http:", "https:"].includes(u.protocol)) return el("span", title);
    const a = el("a", title + " ↗");
    a.href = u.href;
    a.title = title;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  } catch {
    return el("span", title);
  }
}
const sessionPrefix = "abcde.consult.v1.session.";
const activeKey = "abcde.consult.v1.active";
const saved = new WeakMap();
const blank = () => ({
  id: crypto.randomUUID(),
  created: Date.now(),
  turns: [],
  draft: "",
  duration: "",
  trigger: "",
});
const stored = restoreSessions();
let sessions = stored.sessions,
  session = sessions.find((s) => s.id === stored.active) || sessions[0],
  busy = false,
  active = null,
  ready = false,
  ime = -1000,
  drawer = "",
  refs = false,
  lastFocus = null;
const flow = $("flow"),
  mobile = matchMedia("(max-width:720px)"),
  narrow = matchMedia("(max-width:980px)");
let noteOpen = !narrow.matches;
const name = (s) => s.turns[0]?.text || "新问诊",
  say = (text) => {
    $("state").textContent = text;
  },
  pause = (ms) => new Promise((r) => setTimeout(r, ms));
async function api(url, body) {
  const r = await fetch(
    url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : { cache: "no-store" },
  );
  if (!r.ok) throw Error("请求未完成（" + r.status + "），请稍后重试。");
  return r.json();
}
function storageMessage(message) {
  $("storage-status").textContent = message;
}

function restoreSessions() {
  const sessions = [];
  let active = null;
  try {
    active = localStorage.getItem(activeKey);
    for (const key of Object.keys(localStorage)) {
      if (!key.startsWith(sessionPrefix)) continue;
      const raw = localStorage.getItem(key);
      try {
        const s = JSON.parse(raw);
        if (s?.id !== key.slice(sessionPrefix.length) || !Array.isArray(s.turns)) continue;
        saved.set(s, raw);
        sessions.push(s);
      } catch {
        // A damaged record should not stop the other sessions from loading.
        storageMessage("部分会话无法载入。");
      }
    }
  } catch {
    storageMessage("浏览器存储不可用，本次会话只在当前页面保留。");
  }
  sessions.sort((a, b) => b.created - a.created);
  return { sessions: sessions.length ? sessions : [blank()], active };
}

function saveSession(s) {
  try {
    const key = sessionPrefix + s.id;
    if (localStorage.getItem(key) !== (saved.get(s) ?? null)) {
      storageMessage("此会话已在另一个标签页更改。当前改动可先导出。");
      return;
    }
    const raw = JSON.stringify(s);
    localStorage.setItem(key, raw);
    saved.set(s, raw);
    storageMessage("会话保存在此浏览器");
  } catch {
    storageMessage("会话暂时无法保存，可先导出。");
  }
}

function rememberSelection(s) {
  try {
    localStorage.setItem(activeKey, s.id);
  } catch {
    storageMessage("浏览器存储不可用，本次会话只在当前页面保留。");
  }
}

function list() {
  const filtered = sessions.filter((s) =>
    name(s).includes($("find").value.trim()),
  );
  $("sessions").replaceChildren();
  $("ns").textContent = sessions.length;
  for (const s of filtered) {
    let b = addButton("", () => {
      if (!busy) {
        activate(s);
        closeDrawer();
      }
    });
    b.className = "session";
    b.setAttribute("aria-current", String(s === session));
    b.disabled = busy;
    b.title = name(s);
    b.append(
      icon("chat"),
      el("span", name(s)),
      el("small", s.turns.length ? s.turns.length + " 轮问诊" : "尚未发送"),
    );
    $("sessions").append(b);
  }
  if (!filtered.length)
    $("sessions").append(el("p", "没有匹配的会话", "muted"));
}
function drawerUI() {
  let overlay =
    (drawer === "nav" && mobile.matches) ||
    (drawer === "notes" && narrow.matches);
  $("rail").classList.toggle("drawer", drawer === "nav");
  $("notes").hidden = narrow.matches ? drawer !== "notes" : !noteOpen;
  document.querySelector(".app").classList.toggle("closed", $("notes").hidden);
  $("notesbtn").setAttribute("aria-expanded", String(!$("notes").hidden));
  $("navbtn").setAttribute("aria-expanded", String(drawer === "nav"));
  $("scrim").hidden = !overlay;
  document.querySelector(".work").inert = overlay;
  document.querySelector("header").inert = overlay;
  $("rail").inert = overlay && drawer !== "nav";
  $("notes").inert = overlay && drawer !== "notes";
}
function closeDrawer() {
  const old = drawer;
  drawer = "";
  drawerUI();
  if (old && lastFocus?.isConnected) lastFocus.focus();
}
function openDrawer(which) {
  lastFocus = document.activeElement;
  drawer = which;
  drawerUI();
  $(which === "nav" ? "new" : "closenotes").focus();
}
$("navbtn").onclick = () => openDrawer("nav");
$("notesbtn").onclick = () => {
  if (narrow.matches) openDrawer("notes");
  else {
    noteOpen = !noteOpen;
    drawerUI();
  }
};
$("closenotes").onclick = () => {
  if (narrow.matches) closeDrawer();
  else {
    noteOpen = false;
    drawerUI();
    $("notesbtn").focus();
  }
};
$("scrim").onclick = closeDrawer;
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && drawer) closeDrawer();
});
narrow.onchange = () => {
  noteOpen = !narrow.matches;
  closeDrawer();
};
mobile.onchange = closeDrawer;
$("find").oninput = list;
function count() {
  const draft = $("q").value;
  if (draft !== session.draft) {
    session.draft = draft;
    saveSession(session);
  }
  const n = interviewV2
    ? session.draft.length
    : session.turns.reduce((sum, t) => sum + t.text.length + 4, 0) +
      session.draft.length;
  $("counter").textContent = n.toLocaleString() + " / 1,200";
}
function lock(v) {
  busy = v;
  refreshChoices();
  $("send").disabled = v || !ready;
  $("new").disabled = v;
  $("stop").hidden = !v;
  $("stop").disabled = !active;
  $("reset").disabled = v;
  $("export").disabled = v || !session.turns.length;
  list();
}
function insert(text) {
  if (busy) return false;
  let t = $("q"),
    next = (t.value.trim() ? t.value.trim() + "\n" : "") + text;
  if (next.length > 1200) {
    say("内容超过 1,200 字，请先缩短输入。");
    return false;
  }
  t.value = next;
  count();
  say("");
  t.focus();
  return true;
}
for (const field of ["duration", "trigger"]) {
  $(field).oninput = (e) => {
    session[field] = e.target.value;
    saveSession(session);
  };
}
$("insert").onclick = () => {
  const parts = [
    session.duration.trim() && "持续时间：" + session.duration.trim(),
    session.trigger.trim() && "加重或缓解因素：" + session.trigger.trim(),
  ].filter(Boolean);
  if (!parts.length) {
    $("duration").focus();
    return;
  }
  if (insert(parts.join("；"))) {
    session.duration = session.trigger = "";
    saveSession(session);
    $("duration").value = $("trigger").value = "";
    closeDrawer();
    $("q").focus();
  }
};
$("attach").onclick = () => $("file").click();
$("file").onchange = async (e) => {
  const s = session,
    f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  if (!/\.txt$/i.test(f.name) || f.size > 64000) {
    say("请选择小于 64 KB 的 TXT 文本。");
    return;
  }
  try {
    const t = (await f.text()).trim();
    if (s !== session) return;
    if (!t || t.includes("\u0000")) {
      say("文件没有可导入的纯文本。");
      return;
    }
    if (insert(t)) say("笔记已放入输入框，检查后再发送。");
  } catch {
    say("文件读取失败。");
  }
};
function sources(r) {
  return [
    ...(r.claims || []).map((c, i) => ({
      title: "[L" + (i + 1) + "] " + (c.evidence.collection || "本地文献") + " · " + c.evidence.book,
      text: c.quote,
      url: c.evidence.source,
    })),
    ...(r.web || []).map((v, i) => ({
      title: "[W" + (i + 1) + "] " + v.title,
      text: v.excerpt,
      url: v.url,
    })),
  ];
}
function tab(v) {
  refs = v;
  $("notebody").hidden = v;
  $("sourcebody").hidden = !v;
  $("tab-note").setAttribute("aria-pressed", String(!v));
  $("tab-ref").setAttribute("aria-pressed", String(v));
}
$("tab-note").onclick = () => tab(false);
$("tab-ref").onclick = () => tab(true);
function sidebar() {
  const t = session.turns;
  $("headtitle").textContent = name(session);
  $("nturn").textContent = t.length + " 条";
  $("no-turn").hidden = !!t.length;
  $("turns").replaceChildren();
  t.forEach((v, i) => {
    const li = el("li");
    li.append(
      addButton(i + 1 + ". " + v.text, () => {
        closeDrawer();
        document
          .querySelectorAll(".turn")
          [i]?.scrollIntoView({ block: "start" });
      }),
    );
    $("turns").append(li);
  });
  const all = new Map(
    t.flatMap((x) => sources(x.result)).map((x) => [x.url, x]),
  );
  $("nref").textContent = all.size;
  $("sourcebody").replaceChildren(el("h3", "本次问诊引用"));
  if (!all.size)
    $("sourcebody").append(
      el("p", "有可引用的资料时，会在这里列出。", "muted"),
    );
  for (const v of all.values()) {
    const entry = el("div", "", "source-entry");
    entry.append(link(v.title, v.url));
    $("sourcebody").append(entry);
  }
  $("export").disabled = busy || !t.length;
  list();
}
$("motion-toggle").onclick = () => {
  const button = $("motion-toggle");
  const stage = $("hero-motion");
  const paused = stage.toggleAttribute("data-paused");
  button.setAttribute("aria-pressed", String(paused));
};

function makeTurn(text, i) {
  const s = el("section", "", "turn");
  s.append(
    el("b", i ? "你的补充" : "你的主诉", "turnlabel"),
    el("p", text, "patient"),
  );
  return s;
}
function refreshChoices() {
  for (const group of $("history").querySelectorAll(".reply-choices")) {
    group.disabled = busy || Number(group.dataset.turn) !== session.turns.length - 1;
  }
}

function fillTurn(sec, t) {
  const r = t.result,
    u = r.urgency === "urgent";
  if (u) sec.classList.add("urgent");
  const answer = el("div", "", "answer");
  answer.append(
    el(
      "h2",
      u
        ? "请优先联系急救"
        : r.phase === "assessment"
          ? "本次辨证结论与方药建议"
          : "问诊助手",
    ),
    ...r.summary.split(/\n\s*\n/).map((paragraph) => {
      if (!paragraph.startsWith("方药建议：")) return el("p", paragraph);
      const advice = el("p", "", "formula-note");
      advice.append(
        el("strong", "方药建议"),
        document.createTextNode(paragraph.slice("方药建议：".length)),
      );
      return advice;
    }),
  );
  sec.append(answer);
  if (r.followup) {
    const f = el("div", "", "follow");
    f.append(el("h3", r.followup_number ? `请再补充 · ${r.followup_number}/${r.followup_total}` : "请再补充"), el("p", r.followup));
    if (r.options?.length) {
      const group = el("fieldset", "", "reply-choices");
      group.dataset.turn = session.turns.indexOf(t);
      group.disabled = busy || session.turns.at(-1) !== t;
      group.append(el("legend", "点选回答，也可以自己输入"));
      for (const answer of r.options) {
        group.append(addButton(answer, () => {
          if (busy || session.turns.at(-1) !== t) return;
          const hadDraft = !!$("q").value.trim();
          if (!insert(answer)) return;
          if (hadDraft) say("已加入草稿，可编辑后发送。");
          else $("form").requestSubmit();
        }));
      }
      f.append(group);
    }
    if (r.plan?.length > 1) {
      const details = el("details", "", "followup-plan");
      const list = el("ol");
      list.append(...r.plan.slice(1).map((question) => el("li", question)));
      details.append(el("summary", "后续拟确认"), list);
      f.append(details);
    }
    sec.append(f);
  }
  if (r.model_status) sec.append(el("small", r.model_status));
  if (!u) {
    const rr = sources(r),
      d = el("details", "", "ref");
    d.append(
      el("summary", "依据与来源（" + rr.length + "）"),
      el("p", r.web_status),
    );
    for (const v of rr) {
      const a = el("article");
      a.append(link(v.title, v.url), el("p", v.text));
      d.append(a);
    }
    sec.append(d);
  }
  if (t.events.length) {
    const d = el("details", "", "past-trace"),
      ol = el("ol");
    ol.append(...t.events.map((e) => el("li", e.detail)));
    d.append(el("summary", "工具记录（" + t.events.length + "）"), ol);
    sec.append(d);
  }
  const bar = el("div", "", "turnbar");
  bar.append(
    addButton("复制本轮回答", async () => {
      try {
        await navigator.clipboard.writeText(
          [
            r.summary,
            r.followup,
            ...sources(r).map((v) => v.title + " " + v.url),
          ]
            .filter(Boolean)
            .join("\n"),
        );
        say("已复制回答和来源。");
      } catch {
        say("无法访问剪贴板，可使用导出功能。");
      }
    }),
  );
  sec.append(bar);
}
let interviewV2 = false;
function layout() {
  const has = !!session.turns.length;
  const last = session.turns.at(-1)?.result;
  $("intro").hidden = $("examples").hidden = has || busy;
  $("q").placeholder = has
    ? "还想补充什么，可以接着说。"
    : "哪里不舒服？大约从什么时候开始？";
  $("qlabel").textContent = last?.phase === "assessment" ? "继续补充，更新本次判断" : has ? "回答追问或补充症状" : "描述你的症状";
  $("latest").hidden =
    !has || flow.scrollHeight - flow.clientHeight - flow.scrollTop < 60;
}
function activate(s, focus = true) {
  session = s;
  rememberSelection(s);
  $("history").replaceChildren();
  s.turns.forEach((t, i) => {
    const sec = makeTurn(t.text, i);
    fillTurn(sec, t);
    $("history").append(sec);
  });
  $("q").value = s.draft;
  $("duration").value = s.duration;
  $("trigger").value = s.trigger;
  count();
  say("");
  tab(false);
  sidebar();
  layout();
  flow.scrollTop = flow.scrollHeight;
  if (focus) $("q").focus();
}
$("new").onclick = () => {
  const s = blank();
  sessions.unshift(s);
  saveSession(s);
  $("find").value = "";
  activate(s);
  closeDrawer();
  $("q").focus();
};
$("reset").onclick = () => {
  if (busy || !confirm("删除当前会话及其浏览器记录？")) return;
  try {
    localStorage.removeItem(sessionPrefix + session.id);
  } catch {
    if (saved.has(session)) {
      storageMessage("无法删除浏览器内的会话记录。");
      return;
    }
  }
  sessions = sessions.filter((s) => s !== session);
  if (!sessions.length) sessions = [blank()];
  activate(sessions[0]);
  closeDrawer();
};
$("export").onclick = () => {
  const content = session.turns
    .map((t, i) =>
      [
        "第 " + (i + 1) + " 轮",
        t.text,
        t.result.summary,
        t.result.followup,
        ...sources(t.result).map((s) => s.title + " " + s.url),
      ]
        .filter(Boolean)
        .join("\n\n"),
    )
    .join("\n\n────────\n\n");
  const a = el("a"),
    url = URL.createObjectURL(
      new Blob(["\ufeff", content], { type: "text/plain;charset=utf-8" }),
    );
  a.href = url;
  a.download = "AbcdE-问诊记录.txt";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
};
$("latest").onclick = () => (flow.scrollTop = flow.scrollHeight);
flow.addEventListener("scroll", layout);
$("q").oninput = count;
$("q").addEventListener("compositionend", () => (ime = performance.now()));
$("q").onkeydown = (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    if (
      !e.isComposing &&
      e.keyCode !== 229 &&
      performance.now() - ime > 500 &&
      !busy
    )
      $("form").requestSubmit();
  }
};
document
  .querySelectorAll("[data-example]")
  .forEach((b) => (b.onclick = () => insert(b.dataset.example)));
$("stop").onclick = async () => {
  if (!active) return;
  try {
    await api("/api/runs/" + active + "/cancel", {});
    $("stop").disabled = true;
    say("已请求停止。");
  } catch (e) {
    say(e.message);
  }
};
$("form").onsubmit = async (e) => {
  e.preventDefault();
  if (!ready || busy) return;
  const s = session,
    text = $("q").value.trim();
  if (!text || (!interviewV2 && text.length < 2)) {
    say("请填写你的症状或回答。");
    return;
  }
  const question = interviewV2
    ? text
    : [...s.turns.map((t) => t.text), text].join("\n补充：");
  if (question.length > 1200) {
    say("本次主诉与补充合计超过 1,200 字，请精简或新建问诊。");
    return;
  }
  if (interviewV2 && s.turns.length >= 24) {
    say("这场问诊已达到会话长度上限，可导出记录或新建问诊。");
    return;
  }
  const sec = makeTurn(text, s.turns.length);
  $("history").append(sec);
  $("events").replaceChildren();
  count();
  $("q").readOnly = true;
  lock(true);
  layout();
  $("live").hidden = false;
  say("正在检查危险信号…");
  flow.scrollTop = flow.scrollHeight;
  let follow = true;
  const onscroll = () => {
    follow = flow.scrollHeight - flow.clientHeight - flow.scrollTop < 60;
  };
  flow.addEventListener("scroll", onscroll);
  try {
    active = (
      await api("/api/runs", {
        question,
        mode: "consult",
        ...(interviewV2
          ? {
              history: s.turns.map((t) => ({
                patient: t.text,
                summary: t.result.summary,
                followup: t.result.followup || "",
                options: t.result.options || [],
                plan: t.result.plan || [],
                phase: t.result.phase || "ask",
              })),
            }
          : {}),
        online: true,
        extended: true,
        personalize: true,
      })
    ).id;
    $("stop").disabled = false;
    for (;;) {
      const j = await api("/api/runs/" + active);
      $("events").replaceChildren(...j.events.map((v) => el("li", v.detail)));
      if (j.state === "done") {
        const t = { text, result: j.result, events: j.events };
        s.turns.push(t);
        $("q").value = "";
        s.draft = "";
        saveSession(s);
        fillTurn(sec, t);
        sec.classList.add("just-answered");
        say("");
        if (follow) sec.scrollIntoView({ block: "start" });
        break;
      }
      if (j.state === "failed" || j.state === "cancelled")
        throw Error(j.error || "本轮已停止，可修改后重试。");
      say(
        j.state === "stopping"
          ? "正在停止…"
          : j.events.at(-1)?.detail || "正在处理…",
      );
      await pause(400);
    }
  } catch (err) {
    sec.remove();
    say(err.message);
  } finally {
    active = null;
    flow.removeEventListener("scroll", onscroll);
    $("live").hidden = true;
    $("q").readOnly = false;
    lock(false);
    count();
    sidebar();
    layout();
  }
};
async function connect() {
  lock(false);
  try {
    const s = await api("/api/library");
    if (!s.consultation) throw Error("当前服务未开启问诊。");
    interviewV2 = s.interview_version === 2;
    ready = true;
    $("connection").classList.add("ok");
    $("connection").textContent = "本地服务在线";
    if (!s.configured)
      $("privacy").textContent = "模型尚未配置，本轮可用本地资料及联网主题检索。";
  } catch (e) {
    say(e.message);
    $("connection").textContent = "服务未连接";
  }
  lock(false);
}
drawerUI();
activate(session, false);
connect();
