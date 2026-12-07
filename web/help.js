/* Job Hunter Lite 2.0 Help me (owner 30 Nov 2026: "use the help we have developed for Job Hunter"): Job Hunter 1.4's side panel,
   adapted for Lite. A "Help me" button in the header, the ? key, and any element with data-help="<article id>" open it. Articles
   come from /api/help (pipeline/helpdocs.py reads web/help/*.md). Read-only: no POST, nothing is sent anywhere. Loaded by app.html. */
(() => {
  const H = {data: null, open: false, view: "home", arg: null, back: []};
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const SCREENS = {digest: "Daily job search", job: "Job Detail", tracker: "Applied Tracker", history: "All History", pipeline: "Pipeline", sources: "Job sites", ai: "Choose your AI",
    companies: "Companies", setup: "Settings", focus: "Focus your search", track: "Search tab", build: "My CVs and letters", master: "Master CV"};
  const EXAMPLES = [["How does Job Hunter Lite work?", "start-how-it-works"], ["Why is this job 6.5?", "daily-score"],
    ["How do I connect an AI?", "ai-choose"], ["How do I make a CV?", "docs-create"]];
  const FALLBACK_STUCK = ["stuck-few-jobs", "stuck-check-skipped", "stuck-not-reachable", "stuck-setup-stopped"];

  /* ---------- styles (brand variables from /brand.css) */
  const css = `
#helpBtn .ms{color:var(--primary)}
aside.help{position:fixed;top:0;right:0;bottom:0;width:420px;max-width:100vw;z-index:70;background:var(--surface);border-left:1px solid var(--line);
  box-shadow:-12px 0 32px -12px rgba(15,23,42,.18);display:flex;flex-direction:column;font-size:.9375rem;line-height:1.6}
aside.help[hidden]{display:none}
.hp-top{display:flex;align-items:center;gap:8px;padding:14px 16px 10px;border-bottom:1px solid var(--line)}
.hp-top h2{margin:0;font-size:1.05rem;font-weight:700;flex:1}
.hp-x{border:0;background:transparent;cursor:pointer;padding:4px;border-radius:6px;color:var(--ink-3)} .hp-x:hover{background:var(--surf)}
.hp-search{padding:12px 16px 4px}
.hp-search input{width:100%;padding:9px 12px;border:1px solid var(--line-2);border-radius:8px;font:inherit;background:var(--surface);color:var(--ink)}
.hp-search input:focus{outline:0;box-shadow:0 0 0 3px var(--primary-ring);border-color:var(--primary)}
.hp-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.hp-chip{font-size:.75rem;padding:3px 10px;border-radius:999px;border:1px solid var(--line);background:var(--surf-low);color:var(--ink-3);cursor:pointer}
.hp-chip:hover{border-color:var(--primary);color:var(--primary)}
.hp-body{flex:1;overflow:auto;padding:4px 16px 16px}
.hp-h{margin:16px 0 4px;font-size:.6875rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-3)}
.hp-row{display:flex;gap:10px;align-items:flex-start;padding:8px 4px;border-top:1px solid var(--line);cursor:pointer;color:var(--ink);text-decoration:none}
.hp-row:hover .t{color:var(--primary)} .hp-row .ms{color:var(--ink-3);margin-top:2px}
.hp-row .t{font-weight:600;font-size:.875rem;display:block} .hp-row .s{font-size:.8125rem;color:var(--mute);display:block;line-height:1.4}
.hp-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.hp-shelf{border:1px solid var(--line);border-radius:10px;padding:8px 10px;cursor:pointer;background:var(--surface);text-align:left;font:inherit;color:inherit}
.hp-shelf:hover{border-color:var(--primary);background:var(--primary-tint)}
.hp-shelf b{display:block;font-size:.8125rem} .hp-shelf span{font-size:.75rem;color:var(--mute);line-height:1.35;display:block}
.hp-back{border:0;background:transparent;color:var(--primary);cursor:pointer;padding:10px 0 0;font:inherit;font-size:.8125rem;display:inline-flex;align-items:center;gap:4px}
.hp-foot{padding:8px 16px;border-top:1px solid var(--line);font-size:.75rem;color:var(--mute)}
.hp-art h1{font-size:1.25rem;line-height:1.35;margin:10px 0 6px} .hp-art h2{font-size:1rem;margin:18px 0 4px} .hp-art h3{font-size:.9375rem;margin:14px 0 2px}
.hp-art p{margin:6px 0} .hp-art ul,.hp-art ol{margin:6px 0;padding-left:22px} .hp-art li{margin:3px 0}
.hp-art code{font-family:var(--mono);font-size:.8125rem;background:var(--surf);padding:1px 5px;border-radius:4px}
.hp-art a{color:var(--primary)}
.hp-art .note{margin:10px 0;padding:8px 12px;border-radius:8px;background:var(--primary-tint);border:1px solid var(--line-blue);font-size:.875rem}
.hp-art .note.warn{background:var(--warn-tint);border-color:var(--warn)} .hp-art .note.fill{background:var(--surf);border-style:dashed;border-color:var(--line-2)}
.hp-art table{border-collapse:collapse;width:100%;font-size:.8125rem;margin:8px 0} .hp-art th,.hp-art td{border:1px solid var(--line);padding:4px 6px;text-align:left;vertical-align:top}
.hp-art th{background:var(--surf-low)}
.hp-sum{color:var(--ink-3);margin:0 0 8px;font-size:.875rem}
.hp-tag{display:inline-block;font-size:.6875rem;font-weight:700;padding:1px 8px;border-radius:999px;background:var(--warn-tint);color:var(--warn-ink);margin-right:6px;vertical-align:middle}
.hp-tag.own{background:var(--surf);color:var(--ink-3)}
.hp-ask{margin:12px 0;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--surf-low)}
.hp-ask pre{white-space:pre-wrap;font-family:var(--mono);font-size:.75rem;margin:6px 0 8px;color:var(--ink-2)}
.hp-keys{display:grid;grid-template-columns:1fr 1fr;gap:6px 12px;padding:8px 4px;font-size:.8125rem;color:var(--ink-2)}
.hq{display:inline-flex;align-items:center;justify-content:center;width:18px;height:18px;border-radius:50%;border:1px solid var(--line-2);
  background:var(--surface);color:var(--ink-3);font:700 11px/1 var(--sans);cursor:pointer;vertical-align:middle;margin-left:4px;padding:0}
.hq:hover,.hq:focus-visible{border-color:var(--primary);color:var(--primary);outline:0}
@media (max-width:860px){aside.help{left:0;right:auto;width:100vw;bottom:56px;border-left:0}}
@media (max-width:768px){#helpBtn .t{display:none}}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);

  /* ---------- the button and the panel */
  const right = document.querySelector("header.top .right");
  const btn = document.createElement("button");
  btn.className = "btn"; btn.id = "helpBtn"; btn.type = "button"; btn.title = "Help me (press ?)";
  btn.setAttribute("aria-controls", "helpPanel"); btn.setAttribute("aria-expanded", "false");
  btn.innerHTML = `<span class="ms">help</span><span class="t">Help me</span>`;
  if (right) right.insertBefore(btn, document.getElementById("runBtn"));
  const panel = document.createElement("aside");
  panel.className = "help"; panel.id = "helpPanel"; panel.hidden = true; panel.setAttribute("aria-label", "Help me");
  panel.innerHTML = `<div class="hp-top"><span class="ms" style="color:var(--primary)">help</span><h2>Help me</h2>
      <button class="hp-x" type="button" id="hpClose" aria-label="Close help"><span class="ms">close</span></button></div>
    <div class="hp-search"><input type="search" id="hpQ" placeholder="Ask how Job Hunter Lite works" aria-label="Search help" autocomplete="off"></div>
    <div class="hp-body" id="hpBody" aria-live="polite"></div>
    <div class="hp-foot">Press <code>?</code> anywhere to open Help, <code>Esc</code> to close it.</div>`;
  document.body.appendChild(panel);
  const body = panel.querySelector("#hpBody"), q = panel.querySelector("#hpQ");

  const screen = () => (location.hash || "#/digest").split("/")[1] || "digest";
  const byId = id => (H.data?.articles || []).find(a => a.id === id);
  const visible = () => true;                               // Lite has no owner-only articles
  const list = () => (H.data?.articles || []).filter(visible);

  async function load() {
    if (H.data) return H.data;
    const r = await fetch("/api/help"); if (!r.ok) throw new Error("HTTP " + r.status);
    H.data = await r.json();
    return H.data;
  }

  /* ---------- Markdown (the subset docs/HELP_WRITING_GUIDE.md allows) */
  function inline(s) {
    const codes = [];
    s = esc(s).replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
    s = s.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, t, u) => {
      if (u.startsWith("#help:")) return `<a href="#" data-help="${u.slice(6)}">${t}</a>`;
      if (u.startsWith("#/")) return `<a href="${u}">${t}</a>`;
      if (/^https?:\/\//.test(u)) return `<a href="${u}" target="_blank" rel="noopener">${t}</a>`;
      return t;
    });
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[i]}</code>`);
  }
  function md(src) {
    const lines = src.replace(/\r/g, "").split("\n"), out = [];
    let i = 0;
    while (i < lines.length) {
      const l = lines[i];
      if (!l.trim()) { i++; continue; }
      let m;
      if ((m = l.match(/^(#{2,3})\s+(.*)$/))) { const n = m[1].length; out.push(`<h${n}>${inline(m[2])}</h${n}>`); i++; continue; }
      if (/^\s*[-*]\s+/.test(l)) {
        const items = []; while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) { let t = lines[i].replace(/^\s*[-*]\s+/, ""); i++;
          while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) t += " " + lines[i++].trim(); items.push(`<li>${inline(t)}</li>`); }
        out.push(`<ul>${items.join("")}</ul>`); continue;
      }
      if (/^\s*\d+\.\s+/.test(l)) {
        const items = []; while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) { let t = lines[i].replace(/^\s*\d+\.\s+/, ""); i++;
          while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) t += " " + lines[i++].trim(); items.push(`<li>${inline(t)}</li>`); }
        out.push(`<ol>${items.join("")}</ol>`); continue;
      }
      if (/^>\s?/.test(l)) {
        const parts = []; while (i < lines.length && /^>\s?/.test(lines[i])) parts.push(lines[i++].replace(/^>\s?/, ""));
        const t = parts.join(" "), cls = /^\*\*(Warning|Beta)/.test(t) ? "note warn" : /^\*\*To fill in/.test(t) ? "note fill" : "note";
        out.push(`<div class="${cls}">${inline(t)}</div>`); continue;
      }
      if (/^\|/.test(l)) {
        const rows = []; while (i < lines.length && /^\|/.test(lines[i])) rows.push(lines[i++]);
        const cells = r => r.replace(/^\|/, "").replace(/\|\s*$/, "").split("|").map(c => c.trim());
        const sep = rows.length > 1 && /^\|[\s:|-]+\|?\s*$/.test(rows[1]);
        const head = sep ? `<tr>${cells(rows[0]).map(c => `<th>${inline(c)}</th>`).join("")}</tr>` : "";
        const bodyRows = (sep ? rows.slice(2) : rows).map(r => `<tr>${cells(r).map(c => `<td>${inline(c)}</td>`).join("")}</tr>`).join("");
        out.push(`<table>${head}${bodyRows}</table>`); continue;
      }
      const para = []; while (i < lines.length && lines[i].trim() && !/^(#{2,3}\s|\s*[-*]\s+|\s*\d+\.\s+|>|\|)/.test(lines[i])) para.push(lines[i++].trim());
      out.push(`<p>${inline(para.join(" "))}</p>`);
    }
    return out.join("\n");
  }

  /* ---------- search: every word must appear somewhere; title and keywords weigh most */
  const fold = s => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  function search(text) {
    const words = fold(text).split(/[^a-z0-9.]+/).filter(w => w.length > 1 && !STOP.has(w));
    if (!words.length) return [];
    const scored = list().map(a => {
      const t = fold(a.title), k = fold((a.keywords || []).join(" ")), s = fold(a.summary), b = fold(a.body);
      let score = 0, hits = 0;
      for (const w of words) { const h = (t.includes(w) ? 6 : 0) + (k.includes(w) ? 4 : 0) + (s.includes(w) ? 2 : 0) + (b.includes(w) ? 1 : 0); if (h) hits++; score += h; }
      return {a, score: score + (hits === words.length ? 10 : 0), hits};
    }).filter(x => x.hits && x.hits >= Math.ceil(words.length / 2));
    return scored.sort((x, y) => y.score - x.score).slice(0, 12).map(x => x.a);
  }
  const STOP = new Set("the a an and or of to in on for is it my i do how what why can does this that with be are me your you we our".split(" "));

  /* ---------- views */
  const row = a => `<a class="hp-row" href="#" data-help="${esc(a.id)}"><span class="ms">${a.shelf === "stuck" ? "warning" : "article"}</span>
    <span><span class="t">${a.beta ? `<span class="hp-tag">Beta</span>` : ""}${esc(a.title)}</span><span class="s">${esc(a.summary || "")}</span></span></a>`;
  const backBtn = () => H.back.length ? `<button class="hp-back" type="button" id="hpBack"><span class="ms">arrow_back</span>Back</button>` : "";

  function home() {
    const sc = screen(), here = list().filter(a => (a.screens || []).includes(sc));
    const howto = here.filter(a => a.shelf !== "stuck").slice(0, 6);
    let stuck = here.filter(a => a.shelf === "stuck").slice(0, 4);
    if (!stuck.length) stuck = FALLBACK_STUCK.map(byId).filter(Boolean).filter(visible);
    const shelves = (H.data.shelves || []).filter(s => s.id !== "stuck" && list().some(a => a.shelf === s.id));
    return `<div class="hp-chips">${EXAMPLES.filter(([, id]) => byId(id)).map(([t, id]) => `<button class="hp-chip" type="button" data-help="${id}">${esc(t)}</button>`).join("")}</div>
      ${howto.length ? `<div class="hp-h">On this screen: ${esc(SCREENS[sc] || sc)}</div>${howto.map(row).join("")}` : ""}
      <div class="hp-h">Browse</div>
      <div class="hp-grid">${shelves.map(s => `<button class="hp-shelf" type="button" data-shelf="${s.id}"><b>${esc(s.title)}</b><span>${esc(s.blurb)}</span></button>`).join("")}</div>
      <div class="hp-h">Help, I'm stuck</div>${stuck.map(row).join("")}
      <a class="hp-row" href="#" data-shelf="stuck"><span class="ms">list</span><span><span class="t">Every problem and its fix</span></span></a>
      <div class="hp-h">Keyboard shortcuts</div>${keys()}
      <div class="hp-h">Still stuck</div>
      ${["ref-ask-for-help", "ref-whats-new"].map(byId).filter(Boolean).map(row).join("")}`;
  }
  // the key hint lives here now, not in the header (21 Nov 2026); the keys work on the Daily Digest and on a job's page
  const KEYS = [["J", "K"], "next or previous job (Daily job search)"], KEYLIST = [KEYS, [["O"], "open the ad"], [["A"], "Applied"], [["S"], "Skip"],
    [["Enter"], "the job's page"], [["?"], "open or close Help"], [["Esc"], "close a panel"]];
  const keys = () => `<div class="hp-keys">${KEYLIST.map(([k, t]) => `<span>${k.map(x => `<kbd>${esc(x)}</kbd>`).join(" ")} ${esc(t)}</span>`).join("")}</div>
      ${byId("ref-shortcuts") ? `<a class="hp-row" href="#" data-help="ref-shortcuts"><span class="ms">keyboard</span><span><span class="t">All keyboard shortcuts</span></span></a>` : ""}`;
  function shelf(id) {
    const s = (H.data.shelves || []).find(x => x.id === id) || {title: id, blurb: ""};
    return `${backBtn()}<div class="hp-art"><h1>${esc(s.title)}</h1><p class="hp-sum">${esc(s.blurb)}</p></div>${list().filter(a => a.shelf === id).map(row).join("")}`;
  }
  function results(text) {
    const r = search(text);
    return `<div class="hp-h">${r.length ? `Results for "${esc(text)}"` : `Nothing found for "${esc(text)}"`}</div>
      ${r.map(row).join("") || `<p class="hp-sum">Try other words, or browse the shelves. Still stuck? ${byId("ref-ask-for-help") ? `<a href="#" data-help="ref-ask-for-help">Ask for help</a>.` : ""}</p>`}`;
  }
  function details() {
    const d = H.data;
    return [`${d.product} ${d.version} (on this computer, ${navigator.platform || "unknown system"})`, `Screen: ${SCREENS[screen()] || screen()} (${location.hash || "#/digest"})`,
      `Browser: ${navigator.userAgent}`, `Time: ${new Date().toString()}`, "", "What I clicked:", "What I saw (the exact message):"].join("\n");
  }
  function article(id) {
    const a = byId(id);
    if (!a || !visible(a)) return `${backBtn()}<p class="hp-sum" style="margin-top:12px">This help article is not available in this copy.</p>`;
    const sh = (H.data.shelves || []).find(s => s.id === a.shelf);
    const next = list().filter(x => x.shelf === a.shelf && x.id !== a.id).slice(0, 4);
    const ask = a.id === "ref-ask-for-help" ? `<div class="hp-ask"><b>Details to send with your question</b>
        <pre id="hpDetails">${esc(details())}</pre>
        <button class="btn" type="button" id="hpCopy"><span class="ms">content_copy</span>Copy details</button>
        ${H.data.support_email ? ` <a class="btn ghost" id="hpMail" href="mailto:${esc(H.data.support_email)}?subject=${encodeURIComponent(H.data.product + " " + H.data.version + ": help")}"><span class="ms">mail</span>Email support</a>
          <p class="hp-sum" style="margin-top:6px">Support address: <b>${esc(H.data.support_email)}</b></p>`
          : H.data.support ? ` <a class="btn ghost" href="${esc(H.data.support)}" target="_blank" rel="noopener"><span class="ms">open_in_new</span>Open the support page</a>` : ""}
        <p class="hp-sum" style="margin-top:6px">Nothing is sent by Job Hunter Lite. You paste the details into your message yourself.</p></div>` : "";
    return `${backBtn()}<article class="hp-art">
        <div class="hp-h" style="margin-top:10px">${esc(sh ? sh.title : "")}</div>
        <h1>${a.beta ? `<span class="hp-tag">Beta</span>` : ""}${esc(a.title)}</h1>
        ${a.summary ? `<p class="hp-sum">${esc(a.summary)}</p>` : ""}${ask}${md(a.body)}</article>
      ${next.length ? `<div class="hp-h">More on this shelf</div>${next.map(row).join("")}` : ""}`;
  }

  async function render() {
    if (!H.data) body.innerHTML = `<p class="hp-sum" style="margin-top:12px">Loading help…</p>`;
    try { await load(); }
    catch (e) { body.innerHTML = `<p class="hp-sum" style="margin-top:12px">Help could not load (${esc(e.message)}). Reload the page and try again.</p>`; return; }
    body.innerHTML = H.view === "article" ? article(H.arg) : H.view === "shelf" ? shelf(H.arg) : H.view === "search" ? results(H.arg) : home();
    body.scrollTop = 0;
    const b = body.querySelector("#hpBack"); if (b) b.onclick = () => { const p = H.back.pop() || {view: "home"}; H.view = p.view; H.arg = p.arg; render(); };
    const c = body.querySelector("#hpCopy");
    if (c) c.onclick = async () => { const t = body.querySelector("#hpDetails").textContent;
      try { await navigator.clipboard.writeText(t); } catch (e) { const r = document.createRange(); r.selectNodeContents(body.querySelector("#hpDetails")); getSelection().removeAllRanges(); getSelection().addRange(r); }
      try { toast("Details copied"); } catch (e) {} };          // app.html's toast
  }
  function go(view, arg) {
    if (H.view !== view || H.arg !== arg) H.back.push({view: H.view, arg: H.arg});
    H.view = view; H.arg = arg; render();
  }
  function show(open, focus = true) {
    H.open = open; panel.hidden = !open; btn.setAttribute("aria-expanded", String(open));
    if (open) { render(); if (focus) setTimeout(() => q.focus(), 0); } else btn.focus();
  }
  function openArticle(id) { if (!H.open) { H.back = []; H.view = "home"; show(true, false); } go("article", id); }

  /* ---------- wiring */
  btn.onclick = () => { if (H.open) show(false); else { H.view = "home"; H.arg = null; H.back = []; q.value = ""; show(true); } };
  panel.querySelector("#hpClose").onclick = () => show(false);
  let tq; q.oninput = () => { clearTimeout(tq); tq = setTimeout(() => { const t = q.value.trim(); if (t) { if (H.view !== "search") H.back.push({view: H.view, arg: H.arg}); H.view = "search"; H.arg = t; render(); } else { H.view = "home"; H.back = []; render(); } }, 150); };
  q.onkeydown = e => { if (e.key === "Escape") { e.stopPropagation(); if (q.value) { q.value = ""; q.oninput(); } else show(false); } };
  document.addEventListener("click", e => {
    const h = e.target.closest("[data-help]"); if (h) { e.preventDefault(); openArticle(h.dataset.help); return; }
    const s = e.target.closest("#helpPanel [data-shelf]"); if (s) { e.preventDefault(); go("shelf", s.dataset.shelf); }
  });
  document.addEventListener("keydown", e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Escape" && H.open) { show(false); return; }
    if (e.key === "?" && !e.target.closest("input,textarea,select,[contenteditable]")) { e.preventDefault(); if (H.open) show(false); else btn.click(); }
  }, true);
  window.addEventListener("hashchange", () => { if (H.open && H.view === "home") render(); });
  window.openHelp = id => {                                     // openHelp() = the Help home, openHelp("<id>") = that article
    if (id) return openArticle(id);
    if (!H.open) return btn.click();
    H.view = "home"; H.arg = null; H.back = []; q.value = ""; render();
  };
})();
