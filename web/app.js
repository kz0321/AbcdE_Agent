const el = (id) => document.getElementById(id);
const make = (tag, text) =>
  Object.assign(document.createElement(tag), { textContent: text });
const button = (label, fn) => {
  const b = make("button", label);
  b.type = "button";
  b.onclick = fn;
  return b;
};
async function api(url, opts = {}) {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let d = await r.json().catch(() => ({}));
    throw Error(
      typeof d.detail === "string" ? d.detail : "请求失败 " + r.status,
    );
  }
  return r.json();
}
let active = null,
  timer = null,
  view = 0,
  composed = 0;
const verbs = {
  model: "模型决策",
  search: "检索文献",
  read: "展开原文",
  verify: "核对引文",
  lookup: "查找术语",
};
function setBusy(on) {
  el("ask").disabled = on;
  el("stop").hidden = !on;
  el("mode").disabled = on;
  el("extended").disabled = on;
}
function readRow(row, quote) {
  const card = make("article", "");
  card.className = "passage";
  card.append(make("h3", row.book + " / " + (row.section || row.page)));
  if (quote) card.append(make("blockquote", quote));
  card.append(make("p", row.text));
  const a = make("a", "查看来源 ↗");
  a.href = row.source;
  a.target = "_blank";
  a.rel = "noopener";
  card.append(a);
  return card;
}
function cite(row, quote) {
  view++;
  el("reading").replaceChildren(readRow(row, quote));
  el("readerCount").textContent = row.collection;
  el("paging").replaceChildren();
  document.querySelector(".reader").scrollIntoView({ block: "nearest" });
}
async function browse(name, off = 0) {
  const id = ++view;
  const data = await api(
    "/api/book?name=" + encodeURIComponent(name) + "&offset=" + off,
  );
  if (id !== view) return;
  document
    .querySelectorAll("nav button")
    .forEach((b) => b.setAttribute("aria-current", b.dataset.book === name));
  el("readerCount").textContent =
    off + 1 + "–" + Math.min(off + 20, data.total) + " / " + data.total;
  el("reading").replaceChildren(...data.rows.map((r) => readRow(r)));
  el("paging").replaceChildren();
  if (off) el("paging").append(button("上一页", () => browse(name, off - 20)));
  if (off + 20 < data.total)
    el("paging").append(button("下一页", () => browse(name, off + 20)));
  document.querySelector(".reader").scrollTop = 0;
}
function render(result) {
  if (!result) return;
  const box = el("answer");
  box.replaceChildren();
  if (result.status === "abstained") {
    box.append(make("p", result.message));
    return;
  }
  for (const c of result.claims) {
    const a = make("article", c.claim);
    a.className = "claim";
    a.append(
      button(c.evidence.book + " / 查看引文", () => cite(c.evidence, c.quote)),
    );
    box.append(a);
  }
  if (result.claims.length)
    cite(result.claims[0].evidence, result.claims[0].quote);
}
async function poll() {
  if (!active) return;
  try {
    const j = await api("/api/runs/" + active);
    el("events").replaceChildren(
      ...j.events.map((e) =>
        make("li", (verbs[e.tool] || e.tool) + "  " + e.detail),
      ),
    );
    el("state").textContent = {
      running: "正在查证",
      stopping: "正在中止，等待当前调用结束",
      cancelled: "本次查证已中止",
      done: "已完成",
      failed: j.error,
    }[j.state];
    if (["running", "stopping"].includes(j.state)) {
      timer = setTimeout(poll, 650);
      return;
    }
    render(j.result);
    active = null;
    sessionStorage.removeItem("run");
    setBusy(false);
  } catch (e) {
    el("state").textContent = e.message;
    active = null;
    setBusy(false);
    sessionStorage.removeItem("run");
  }
}
function openRun(q) {
  el("workspace").hidden = true;
  el("run").hidden = false;
  el("asked").textContent = q;
  el("answer").replaceChildren();
  el("events").replaceChildren();
}
el("form").onsubmit = async (e) => {
  e.preventDefault();
  if (active || el("ask").disabled) return;
  const question = el("question").value.trim();
  if (question.length < 2) return;
  setBusy(true);
  openRun(question);
  el("state").textContent = "正在提交";
  try {
    const j = await api("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        mode: el("mode").value,
        extended: el("extended").checked,
      }),
    });
    active = j.id;
    sessionStorage.setItem("run", JSON.stringify([active, question]));
    await poll();
  } catch (err) {
    el("state").textContent = err.message;
    setBusy(false);
  }
};
el("stop").onclick = async () => {
  if (active)
    try {
      await api("/api/runs/" + active + "/cancel", { method: "POST" });
      el("state").textContent = "已请求中止";
    } catch (e) {
      el("state").textContent = e.message;
    }
};
el("question").oncompositionend = () => (composed = Date.now());
el("question").onkeydown = (e) => {
  if (
    e.key === "Enter" &&
    (e.ctrlKey || e.metaKey) &&
    !e.isComposing &&
    Date.now() - composed > 500
  ) {
    e.preventDefault();
    el("form").requestSubmit();
  }
};
const draft = el("question");
draft.value = sessionStorage.getItem("draft") || "";
draft.oninput = () => sessionStorage.setItem("draft", draft.value);
document.querySelectorAll("[data-q]").forEach(
  (b) =>
    (b.onclick = () => {
      draft.value = b.dataset.q;
      draft.oninput();
      draft.focus();
    }),
);
(async () => {
  try {
    const s = await api("/api/library");
    el("libraryStatus").textContent =
      s.books.length + " 部医籍 / " + s.passages.toLocaleString() + " 段";
    for (const book of s.books) {
      const b = button(book.name, () =>
        browse(book.name).catch(
          (e) => (el("readerCount").textContent = e.message),
        ),
      );
      b.dataset.book = book.name;
      b.append(make("small", book.passages.toLocaleString()));
      el("books").append(b);
    }
    if (Object.keys(s.external).length) {
      el("extend").hidden = false;
      el("extInfo").textContent = Object.keys(s.external).join(" / ");
    }
    if (!s.configured) {
      el("libraryStatus").title = "浏览可用，DeepSeek 密钥尚未设置";
    }
    const saved = JSON.parse(sessionStorage.getItem("run"));
    if (saved) {
      [active] = saved;
      openRun(saved[1]);
      setBusy(true);
      await poll();
    }
  } catch (e) {
    el("libraryStatus").textContent = e.message;
  }
})();
