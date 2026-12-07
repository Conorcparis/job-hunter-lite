/* CV / quote add-on UI (tabs Build + Master CV). Loaded by app.html only when /api/stats says career_enabled.
   Uses app.html's helpers ($, $$, api, post, esc, toast, docChips). All model work runs server-side as one background task:
   Jev (OpenRouter, the add-on's $ cap) screens and picks the track; the writers run on the Claude plan (2026-10-23). */
const C = {info: null, kind: "cv", poll: null};
const KIND = {cv: "CV + cover letter", quote: "Quote / pitch"};
const VERD = {met: ["check_circle", "var(--ok-ink)"], partial: ["adjust", "var(--warn-ink)"], missing: ["cancel", "#B91C1C"]};
const GATE = {pass: ["verified", "var(--ok-ink)", "Ready to send"], warn: ["warning", "var(--warn-ink)", "Look at the points below"], fail: ["block", "#B91C1C", "Not ready: fix the points below"]};
const STATUSES = {cv: ["draft", "applied", "interviewing", "offer", "accepted", "declined", "rejected", "withdrawn"],
                  quote: ["draft", "sent", "negotiating", "won", "lost", "withdrawn"]};

async function cinfo() { C.info = await api("/api/career/info"); return C.info; }
const modelSel = (id, cur) => `<select id="${id}">${(C.info?.models || []).map(([v, l]) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
const spendLine = () => C.info ? `<span class="mono muted">AI spend on CVs ${usd(C.info.spend_total)} of ${usd(C.info.cap)} limit${C.info.provider === "claude-code" ? " · written on your Claude plan" : ""}</span>` : "";

function taskPanel(t) {
  if (!t || (!t.running && !t.error && !t.log?.length)) return "";
  return `<section class="card" id="taskCard"><div class="ins-h"><h3>${t.running ? `<span class="busy">Working…</span>` : t.error ? "Stopped" : "Finished"}</h3><span class="mono muted">${esc({start: "Checking your fit", quick: "Writing your CV", review: "AI recruiter review", fix: "Fixing the gaps", v2scan: "Checking your fit", write: "Writing", v2build: "Writing your CV", v2hm: "Note to the hiring manager", edit: "Checking your edit", pdf: "Making the PDF"}[t.kind] || "")}</span></div>
    ${t.running ? `<div class="pbar ind" role="progressbar" aria-label="Working on your CV"><i></i></div>` : ""}
    <pre class="small" style="white-space:pre-wrap;margin:0;max-height:220px;overflow:auto">${esc((t.log || []).join("\n"))}</pre>
    ${t.error ? `<div class="box b" style="margin-top:10px"><span class="ms">error</span><div>${esc(t.error)}</div></div>` : ""}</section>`;
}

async function follow(onDone) {          // poll the one background task, then call onDone(result)
  clearTimeout(C.poll);
  const t = await api("/api/career/task"); const el = $("#taskSlot"); if (el) el.innerHTML = taskPanel(t);
  if (t.running) { C.poll = setTimeout(() => follow(onDone), 1500); return; }
  if (!t.error && t.result) onDone(t.result);
}

/* ===================== Create my CV (owner, 30 Nov 2026): one button on every job, then three steps with one main
   button each: 1 Check my fit, 2 Your CV, 3 Apply. Plain words; Jev is never mentioned when it is off; the expert
   settings (profile, language, AI Brain, the detailed fit) sit under "More options". */
const jevOn = () => !!(C.info && C.info.jev);
const DOCNAME = {cv: "CV", cover_letter: "Cover letter", pitch: "Pitch and quote"};
const STATUS_PLAIN = {draft: "Started", applied: "Applied", interviewing: "Interviewing", offer: "Offer", accepted: "Accepted",
  declined: "Declined", rejected: "Not taken", withdrawn: "Withdrawn", sent: "Sent", negotiating: "Negotiating", won: "Won", lost: "Lost"};
const stepNames = kind => kind === "quote" ? ["Check the brief", "Your pitch and quote", "Send it"] : ["Your CV", "Recruiter review (optional)", "Apply"];
function cvSteps(kind, cur, done) {
  return `<ol class="cvsteps" aria-label="Steps">${stepNames(kind).map((s, i) => `<li class="${done[i] ? "done" : ""} ${i + 1 === cur ? "now" : ""}" ${i + 1 === cur ? 'aria-current="step"' : ""}><span class="n">${done[i] ? "✓" : i + 1}</span>${esc(s)}</li>`).join("")}</ol>`;
}
function appStage(a) {                   // In progress until you press Finished (owner 1 Dec 2026)
  if (a.finished) return "Finished";
  const st = a.status && a.status !== "draft" ? (STATUS_PLAIN[a.status] || a.status) + " · " : "";
  return st + ((a.artifacts || []).some(x => x.kind === "cv" || x.kind === "pitch") ? (a.kind === "quote" ? "Quote ready" : "CV ready") : "Started");
}
const appRow = a => `<tr class="click" data-app="${esc(a.id)}"><td><div class="t">${esc(niceCompany(a.company) || "—")}</div><div class="c">${esc(a.title || "")}</div></td>
  <td><span class="tag" ${a.finished ? 'style="color:var(--ok-ink)"' : ""}>${esc(appStage(a))}</span></td>
  <td class="small">${(a.artifacts || []).map(x => `${DOCNAME[x.kind] || x.kind} (${esc(x.lang.toUpperCase())})`).join(", ") || "–"}</td><td class="mono small">${esc(a.created_at.slice(0, 10))}</td>
  <td><button class="btn ghost" data-delapp="${esc(a.id)}" title="Delete this entry and every document written for it" aria-label="Delete"><span class="ms">delete</span></button></td></tr>`;
const appTable = rows => `<div class="tblwrap"><table class="tbl"><thead><tr><th>Company · role</th><th>Where it stands</th><th>Documents</th><th>Started</th><th aria-label="Delete"></th></tr></thead><tbody>
  ${rows.map(appRow).join("")}</tbody></table></div>`;
function appTables(apps) {
  const open = apps.filter(a => !a.finished), done = apps.filter(a => a.finished);
  return `<h3 style="margin:4px 0 8px">In progress <span class="mono muted">${open.length}</span></h3>
    ${open.length ? appTable(open) : `<div class="empty small">Nothing in progress. Open a job and press <b>Create my CV</b>.</div>`}
    ${done.length ? `<details style="margin-top:14px"><summary><b>Finished</b> <span class="mono muted">${done.length}</span> <span class="small muted">· open one to see it again, or press Reopen on its page</span></summary>${appTable(done)}</details>` : ""}`;
}

/* ===================== My CVs and letters (the list) */
async function viewBuild(arg) {
  try { await cinfo(); } catch (e) {          // no master CV yet (the add-on answers 400): say so plainly; anything else is a real error
    if (!/ 400$/.test(e.message)) throw e;
    $("#view").innerHTML = `<div class="ins-h" style="margin-bottom:12px"><h1 style="margin:0">My CVs and letters</h1></div>
      <section class="card empty"><span class="ms">badge</span>Upload your CV first. Your CVs and letters are written from it.
      <div style="margin-top:10px"><a class="btn pri" href="#/master"><span class="ms">upload_file</span>Upload your CV</a></div></section>`;
    return;
  }
  if (arg && arg.startsWith("app:")) return viewApp(arg.slice(4));
  if (arg && arg.startsWith("job:")) return startForJob(arg.slice(4));
  const apps = await api("/api/career/apps");
  $("#view").innerHTML = `
  <div class="ins-h" style="margin-bottom:12px"><h1 style="margin:0">My CVs and letters</h1>${spendLine()}</div>
  <section class="card"><p class="small muted" style="margin:0 0 10px">Press <b>Create my CV</b> on any job in your Daily job search or your tracker. Every job you start is listed here: click one to carry on.</p>
    ${apps.length ? appTables(apps) : `<div class="empty small">Nothing yet. Open a job and press <b>Create my CV</b>.</div>`}</section>
  <details class="card"><summary><b>Start from a job ad you paste</b> <span class="small muted">· a job that is not in your search</span></summary>
    <div style="display:flex;gap:10px;flex-wrap:wrap;margin:12px 0">
      ${Object.keys(KIND).map(k => `<button class="chip ${C.kind === k ? "on" : ""}" data-kind="${k}">${k === "cv" ? "CV and cover letter" : "Quote for a freelance job"}</button>`).join("")}</div>
    <label class="small muted" for="cbText">Paste the whole ${C.kind === "cv" ? "job ad" : "brief"}</label>
    <textarea id="cbText" style="min-height:180px" placeholder="Paste the whole text here…"></textarea>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin-top:10px">
      <input type="search" id="cbCompany" placeholder="Company" aria-label="Company"><input type="search" id="cbTitle" placeholder="Job title" aria-label="Job title">
      <input type="search" id="cbUrl" placeholder="Link to the ad (optional)" aria-label="Link to the ad"></div>
    <div style="margin-top:12px"><button class="btn pri" id="cbGo"><span class="ms">${C.kind === "cv" ? "edit_note" : "fact_check"}</span>${C.kind === "cv" ? "Create my CV" : "Check the brief"}</button></div></details>
  <details class="card" id="jdCard"><summary><b>Start from an email</b> <span class="small muted">· a recruiter's message with a job in it</span></summary>
    <p class="small muted" style="margin:10px 0 8px">Paste the whole email. Replies, signatures and forwarded headers are removed, then you check the company and title.</p>
    <textarea id="jdRaw" style="min-height:140px" placeholder="Paste the whole email here…"></textarea>
    <div style="margin-top:8px"><button class="btn" id="jdClean"><span class="ms">cleaning_services</span>Tidy up the email</button></div>
    <div id="jdOut"></div></details>
  <div id="taskSlot"></div>
  <details class="card"><summary><b>Advanced settings</b> <span class="small muted">· how the fit is weighed, and the results log</span></summary><div id="v2Slot"></div></details>`;
  renderV2Extras();
  $("#jdClean").onclick = async () => {
    const r = await post("/api/career/jd/clean", {text: $("#jdRaw").value});
    $("#jdOut").innerHTML = `<div class="small muted" style="margin:10px 0 4px">Tidied (${r.removed_chars} characters of email clutter removed). Change anything before you go on.</div>
      ${r.short ? `<div class="box b"><span class="ms">warning</span><div>That is very short: paste the whole job text.</div></div>` : ""}
      <textarea id="jdText" style="min-height:200px">${esc(r.text)}</textarea>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin-top:8px">
        <input type="search" id="jdCompany" placeholder="Company" aria-label="Company" value="${esc(r.company_guess)}"><input type="search" id="jdTitle" placeholder="Job title" aria-label="Job title" value="${esc(r.title_guess)}">
        <input type="search" id="jdUrl" placeholder="Link (optional)" aria-label="Link"></div>
      <div class="small muted" style="margin-top:4px">${r.sender ? "From: " + esc(r.sender) + " · " : ""}the company and title are guesses from the email: correct them.</div>
      <button class="btn pri" id="jdGo" style="margin-top:8px"><span class="ms">edit_note</span>Create my CV</button>`;
    $("#jdGo").onclick = async () => {
      const t = await post("/api/career/quick", {text: $("#jdText").value, company: $("#jdCompany").value, title: $("#jdTitle").value,
                                                  url: $("#jdUrl").value, lang: "auto", model: C.info.default_model});
      if (t.busy) toast("Something else is still running: wait for it to finish"); follow(res => location.hash = "#/build/app:" + res.app_id); };
  };
  $$("[data-kind]").forEach(b => b.onclick = () => { C.kind = b.dataset.kind; viewBuild(); });
  $$("[data-app]").forEach(r => r.onclick = () => location.hash = "#/build/app:" + r.dataset.app);
  $$("[data-delapp]").forEach(b => b.onclick = async e => {
    e.stopPropagation();
    if (!confirm("Delete this entry and every CV and letter written for it (Word and PDF files too)? The job stays in your search and tracker. This cannot be undone.")) return;
    try { await post("/api/career/delete_app", {app_id: b.dataset.delapp}); toast("Deleted"); viewBuild(); } catch (err) { toast("Could not delete it: " + err.message); } });
  $("#cbGo").onclick = async () => {
    const body = {kind: C.kind, text: $("#cbText").value, company: $("#cbCompany").value, title: $("#cbTitle").value, url: $("#cbUrl").value,
                  job_id: "", lang: "auto", model: C.info.default_model};
    if (body.text.trim().length < 200 && !body.url) return toast("Paste the whole job ad");
    const t = await post(C.kind === "cv" ? "/api/career/quick" : "/api/career/start", body); if (t.busy) toast("Something else is still running: wait for it to finish");
    follow(r => location.hash = "#/build/app:" + r.app_id);
  };
  follow(() => {});
}

/* the Create my CV button (Lite 2.0.4, owner 1 Dec 2026): the CV is written at once, then the job's page offers the
   AI recruiter review. A job already started opens its page. */
async function startForJob(jobId) {
  const apps = await api("/api/career/apps");
  const have = apps.find(a => a.job_id === jobId && a.kind === "cv");       // its page offers Create my CV when none is written yet
  if (have) { location.hash = "#/build/app:" + have.id; return; }
  $("#view").innerHTML = `<div class="ins-h" style="margin-bottom:12px"><div><a class="small" href="#/job/${esc(jobId)}">← Back to the job</a><h1 style="margin:4px 0 0">Create my CV</h1></div></div>
    ${cvSteps("cv", 1, [false, false, false])}
    <section class="card big"><h3 style="margin-top:0">Writing your CV for this job</h3><p class="small muted" style="margin:0">It is written from your master CV only, and every fact is checked against it. Usually under a minute.</p><div id="taskSlot"></div></section>`;
  const t = await post("/api/career/quick", {job_id: jobId, lang: "auto", model: C.info.default_model});
  if (t.busy) toast("Something else is still running: wait for it to finish");
  follow(r => location.hash = "#/build/app:" + r.app_id);
}

/* ===================== one job's page */
const reqRow = r => { const [, col] = VERD[r.verdict] || ["", "var(--mute)"];
  const word = {met: "In your CV", partial: "Partly", missing: "Not in your CV"}[r.verdict] || r.verdict || "?";
  return `<div style="display:flex;gap:8px;padding:6px 0;border-bottom:1px solid var(--line)"><span class="tag" style="color:${col};align-self:flex-start">${esc(word)}</span><div class="small"><b>${esc(r.requirement)}</b>
    ${r.evidence_quote ? `<div class="muted">“${esc(r.evidence_quote)}” ${r.verified === false ? `<span class="tag" style="color:#B91C1C">not found word for word in your CV</span>` : ""}</div>` : ""}</div></div>`; };

function gateHtml(g) {
  const [ic, col, label] = GATE[g.status] || ["help", "var(--mute)", g.status];
  return `<div class="small"><span class="ms" style="color:${col};vertical-align:-4px">${ic}</span> <b style="color:${col}">${label}</b>
    <span class="muted"> · ${jevOn() ? `every claim checked against your master CV${g.claims_checked != null ? ` (${g.claims_checked} claims)` : ""}` : "checked against your master CV"}</span></div>
    ${(g.findings || []).length ? `<details ${g.status === "fail" ? "open" : ""} style="margin-top:6px"><summary class="small">${g.findings.length} point(s) to look at</summary>
      ${g.findings.map(f => `<div class="small" style="padding:4px 0;border-bottom:1px solid var(--line)"><span class="tag" style="${f.level === "fail" ? "color:#B91C1C" : ""}">${f.level === "fail" ? "must fix" : "check"}</span> ${esc(f.why)}<div class="muted">… ${esc(f.text)}</div></div>`).join("")}</details>` : ""}`;
}

function quoteHtml(a) {
  const q = a.content.quote; if (!q) return "";
  return `<div style="margin-top:10px"><div class="small"><b>Quote</b> <span class="muted">(rate: ${esc(q.rate_source)}${q.stated_rate_text ? " · the brief says “" + esc(q.stated_rate_text) + "”" : ""})</span></div>
    ${a.content.phases.map((p, i) => `<div style="display:flex;gap:8px;align-items:center;margin-top:6px"><input class="mini" data-ph="${i}" value="${esc(p.name)}" style="flex:1" aria-label="Phase ${i + 1}">
      <input class="mini" data-pd="${i}" type="number" step="0.5" min="0.5" value="${p.days}" style="width:80px" aria-label="Days"> days</div>`).join("")}
    <div style="display:flex;gap:8px;align-items:center;margin-top:8px;flex-wrap:wrap">Day rate € <input class="mini" id="qRate" type="number" value="${q.day_rate}" style="width:90px">
      Discount % <input class="mini" id="qDisc" type="number" value="${q.discount_pct}" style="width:70px">
      <button class="btn" id="qGo" data-art="${esc(a.id)}"><span class="ms">calculate</span>Work it out again</button></div>
    <div class="mono small" style="margin-top:8px">${q.days} days · subtotal €${q.subtotal.toLocaleString()} ${q.discount ? "· discount −€" + q.discount.toLocaleString() : ""} · <b>total excl. VAT €${q.total_ht.toLocaleString()}</b> · valid until ${esc(q.valid_until)}</div></div>`;
}

function artCard(a, main) {
  const files = a.files || {};
  return `<div class="card" style="margin-top:10px;padding:14px"><div class="ins-h"><h3 style="margin:0">${esc(DOCNAME[a.kind] || a.kind)} <span class="tag">${esc(a.lang.toUpperCase())}</span> <span class="muted" style="font-weight:400">version ${a.version}</span></h3>
    <span class="mono muted">${a.content.source === "claude-desktop" ? "written in Claude Desktop" : ""}${a.cost ? " " + usd(a.cost) : ""}${a.pages ? " · " + (a.pages_estimated ? "about " : "") + a.pages + " page(s)" : ""}</span></div>
    ${a.kind === "cv" && a.pages > 2 ? `<div class="box b"><span class="ms">warning</span><div>${a.pages_estimated ? "About " : ""}${a.pages} pages: aim for 2. Shorten the Word file, or write it again.</div></div>` : ""}
    ${a.kind === "cv" ? `<div class="small" style="margin:6px 0"><b>${esc(a.content.headline)}</b></div>
      ${a.content.not_claimable?.length ? `<div class="small muted">Left out because your master CV does not show it: ${a.content.not_claimable.map(esc).join(" · ")}</div>` : ""}` : ""}
    ${a.content.markdown ? `<details class="small" style="margin:6px 0"><summary>The text as written</summary><pre style="white-space:pre-wrap;max-height:260px;overflow:auto">${esc(a.content.markdown)}</pre></details>` : ""}
    ${a.kind === "pitch" ? quoteHtml(a) : ""}
    <div style="margin:8px 0">${gateHtml(a.gate)}</div>
    <div style="display:flex;gap:8px;flex-wrap:wrap">${files.docx ? `<a class="btn ${main ? "pri" : ""}" href="/api/career/file?art=${esc(a.id)}&fmt=docx"><span class="ms">description</span>Download Word</a>` : ""}
      ${files.pdf ? `<a class="btn" href="/api/career/file?art=${esc(a.id)}&fmt=pdf"><span class="ms">picture_as_pdf</span>Download PDF</a>` : `<button class="btn" data-pdf="${esc(a.id)}"><span class="ms">picture_as_pdf</span>Make a PDF</button>`}
      <span style="flex:1"></span><button class="btn ghost" data-delart="${esc(a.id)}" title="Delete this version and its Word and PDF files"><span class="ms">delete</span>Delete</button></div></div>`;
}

/* the detailed fit (More options): what the employer looks for first, your evidence, the weighed score */
const STRENGTH = {DIRECT: "var(--ok-ink)", ADJACENT: "var(--warn-ink)", TRANSFERABLE: "#B91C1C", NONE: "#B91C1C"};
const STRENGTH_WORD = {DIRECT: "Direct", ADJACENT: "Close", TRANSFERABLE: "Transferable", NONE: "None"};
const CHOICE_TXT = {build_anyway: ["edit_note", "Write it anyway, leading with what you have done in this field"], hm_first: ["person_search", "Write to the hiring manager first"], skip: ["block", "Skip this job"]};
function v2Detail(a) {
  const v = a.v2; if (!v) return `<p class="small muted">The detailed fit check has not run for this job.</p><button class="btn" id="v2Scan"><span class="ms">radar</span>Run the detailed fit check</button>`;
  const s = v.scan, g = v.gate, last = v.last, hm = v.hm_note;
  return `<div class="small"><b>Weighed fit ${g.fit}</b> <span class="muted">(the bar is ${g.threshold})</span> · experience in this field: <b>${esc(String(g.domain_gap.rating).toLowerCase())} gap</b>. ${esc(g.domain_gap.reason)}</div>
    <div class="small" style="margin-top:8px"><b>What the employer looks for first</b></div>
    ${s.core_needs.map(n => `<div style="padding:6px 0;border-bottom:1px solid var(--line)" class="small"><span class="tag" style="color:${STRENGTH[n.best_strength]}">${esc(STRENGTH_WORD[n.best_strength] || n.best_strength)}</span>
      <b>${esc(n.need)}</b>${(n.evidence || []).slice(0, 3).map(e => `<div class="muted">${esc(e.fact)}</div>`).join("")}</div>`).join("")}
    <div class="small" style="margin-top:8px"><b>Key number to show:</b> ${esc(s.headline_metric.metric)} ${s.headline_metric.in_master_cv ? `<span class="tag">in your master CV: ${esc(s.headline_metric.value)}</span>` : `<span class="tag" style="color:#B91C1C">not in your master CV</span>`}</div>
    ${v.jev && jevOn() ? `<div class="small muted" style="margin-top:4px">Double-checked by the quick fit check${v.jev.disagree.length ? `: it disagreed on ${v.jev.disagree.map(d => esc(d.sub_score.replace("_", " "))).join(", ")}` : ""}.</div>` : ""}
    ${v.answers.length ? `<details class="small" style="margin-top:8px"><summary>Your answers for this job (${v.answers.length})</summary>${v.answers.map(x => `<div><b>${esc(x.question)}</b><br>${esc(x.answer)}</div>`).join("")}</details>` : ""}
    ${last ? `<div class="small" style="margin-top:10px"><span class="tag" style="color:${last.passed ? "var(--ok-ink)" : "var(--warn-ink)"}">${last.passed ? "Passed the recruiter check" : "Best version after " + v.runs.length + " round(s)"}</span>
      keyword match ${last.coverage}% · recruiter score ${last.score}
      ${last.needs_candidate.length ? `<div style="margin-top:6px"><b>Gaps only you can close</b>${last.needs_candidate.map(x => `<div class="muted">• ${esc(x.gap)} (${esc(x.where)})</div>`).join("")}</div>` : ""}</div>` : ""}
    ${hm ? `<div class="small" style="margin-top:10px"><b>Note to the hiring manager (a draft: you send it)</b>
      <div class="muted">Likely manager: ${esc(hm.manager_search.likely_title)} · ${hm.manager_search.search_hints.map(esc).join(" · ")}</div>
      <pre style="white-space:pre-wrap;margin:6px 0">${esc(hm.note)}</pre></div>` : ""}
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px"><button class="btn" id="v2Hm"><span class="ms">person_search</span>Note to the hiring manager (optional)</button>
      <button class="btn" id="v2Scan"><span class="ms">refresh</span>Check the fit again</button></div>`;
}

const OUTCOMES = ["not sent", "no reply", "interview", "offer", "rejected", "withdrawn"];
async function renderV2Extras() {
  const slot = $("#v2Slot"); if (!slot) return;
  const [s, o] = await Promise.all([api("/api/career/v2/settings"), api("/api/career/v2/outcomes")]);
  const W = s.weights;
  slot.innerHTML = `
  <section style="margin-top:12px"><h3>How the fit is weighed</h3>
    <div style="display:grid;grid-template-columns:repeat(${Object.keys(W).length},minmax(0,1fr));gap:8px;overflow-x:auto" class="small">
      ${Object.keys(W).map(k => `<label style="min-width:0">${esc(k.replace(/_/g, " "))} weight<input class="mini" type="number" min="0" data-w="${k}" value="${W[k]}" style="width:100%"></label>`).join("")}</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-top:8px" class="small">
      <label>Fit bar<input class="mini" type="number" id="v2Thr" value="${s.fit_threshold}"></label>
      <label>Keyword match %<input class="mini" type="number" id="v2Ats" value="${s.min_ats_pct}"></label>
      <label>Recruiter score<input class="mini" type="number" id="v2Min" value="${s.min_score}"></label>
      <label>Rewrites at most<input class="mini" type="number" id="v2Max" min="0" max="5" value="${s.max_rebuilds}"></label></div>
    <label class="small"><input type="checkbox" id="v2Glance" ${s.require_glance_pass ? "checked" : ""}> the 10-second recruiter glance must pass</label>
    <p class="small muted" style="margin:6px 0">A big gap in field experience is always shown, even with a low weight. New weights re-score every job at once.</p>
    <button class="btn pri" id="v2Save"><span class="ms">save</span>Save</button></section>
  <section style="margin-top:16px"><h3>Results log <span class="mono muted">${o.rows.length}</span></h3>
    ${o.rows.length ? `<div class="tblwrap"><table class="tbl"><thead><tr><th>Date</th><th>Company · role</th><th>Fit</th><th>Field gap</th><th>Recruiter score</th><th>Outcome</th><th>Reason given</th></tr></thead><tbody>
      ${o.rows.map(r => `<tr><td class="mono small">${esc(r.date)}</td><td><div class="t">${esc(r.company || "—")}</div><div class="c">${esc(r.role || "")}</div></td><td class="mono">${r.fit}</td><td>${esc(r.domain_gap)}</td>
        <td class="mono">${r.review_score ?? "–"}</td><td><span class="tag">${esc(r.outcome)}</span></td>
        <td><input class="mini" data-reason="${esc(r.app_id)}" value="${esc(r.rejection_reason || "")}" placeholder="if given" aria-label="Reason given"></td></tr>`).join("")}</tbody></table></div>`
      : `<div class="empty small">Nothing yet. Every job you check adds a row; its outcome follows what you mark in the tracker.</div>`}</section>`;
  $("#v2Save").onclick = async () => {
    const weights = {}; $$("[data-w]").forEach(el => weights[el.dataset.w] = el.value);
    try { await post("/api/career/v2/settings", {weights, fit_threshold: $("#v2Thr").value, min_ats_pct: $("#v2Ats").value, min_score: $("#v2Min").value,
                                                  max_rebuilds: $("#v2Max").value, require_glance_pass: $("#v2Glance").checked}); toast("Saved"); renderV2Extras(); }
    catch (e) { toast(e.message); } };
  $$("[data-reason]").forEach(el => el.onchange = async () => { await post("/api/career/v2/reason", {app_id: el.dataset.reason, reason: el.value}); toast("Saved"); });
}

/* Lite 2.0.4 (owner 1 Dec 2026): 1 Your CV (written at once), 2 AI recruiter review (optional, with Fix these gaps), 3 Apply */
function cvStep1(a, cv, letter) {
  if (!cv) return `<section class="card big"><h3 style="margin-top:0">1. Your CV</h3>
    <p class="small muted" style="margin:0 0 10px">Your CV for this job is not written yet. It is written from your master CV only, and every fact is checked against it.</p>
    <button class="btn pri" id="writeMain"><span class="ms">edit_note</span>Create my CV</button></section>`;
  return `<section class="card big"><div class="ins-h"><h3 style="margin:0">1. Your CV</h3><button class="btn" id="writeAgain"><span class="ms">refresh</span>Write it again</button></div>
    ${artCard(cv, true)}
    ${letter ? artCard(letter, false) + `<div style="margin-top:8px"><button class="btn ghost" data-doc="cover_letter"><span class="ms">refresh</span>Write the cover letter again</button></div>`
             : `<div style="margin-top:12px"><button class="btn" data-doc="cover_letter"><span class="ms">mail</span>Write the cover letter</button></div>`}</section>`;
}
function reviewHtml(cv) {
  const r = cv.review;
  if (!r) return `<section class="card big"><h3 style="margin-top:0">2. AI recruiter review <span class="small muted" style="font-weight:400">(optional)</span></h3>
    <p class="small muted" style="margin:0 0 10px">A recruiter's view of this CV: what they take in within 6 seconds, which keywords from the ad are in it, a score out of 100 and the top gaps. Usually under a minute.</p>
    <button class="btn pri" data-rev="${esc(cv.id)}"><span class="ms">person_search</span>AI recruiter review</button></section>`;
  const sc = Math.round(r.score.total), missing = (r.ats.terms || []).filter(t => t.status === "MISSING").map(t => t.term);
  const fix = (r.gaps || []).filter(g => g.type === "FIXABLE IN CV"), you = (r.gaps || []).filter(g => g.type !== "FIXABLE IN CV");
  const gapList = gs => gs.map(g => `<div class="muted">• ${esc(g.gap)}${g.where ? ` <span class="small">(${esc(g.where)})</span>` : ""}</div>`).join("");
  return `<section class="card big"><div class="ins-h"><h3 style="margin:0">2. AI recruiter review</h3><span class="pill ${sc >= 75 ? "p-hi" : sc >= 60 ? "p-mid" : "p-lo"}">${sc} / 100</span></div>
    <div class="small" style="margin-top:8px"><b>What a recruiter sees in 6 seconds:</b> ${esc(r.glance.one_line)}</div>
    <div class="small" style="margin-top:4px"><span class="tag" style="color:${r.glance.core_need_answered === "PASS" ? "var(--ok-ink)" : "#B91C1C"}">${r.glance.core_need_answered === "PASS" ? "Answers what the job needs most" : "Does not show what the job needs most"}</span>
      ${esc(r.glance.reason)} · Would keep reading: <b>${r.glance.keep_reading === "YES" ? "yes" : "no"}</b></div>
    <div class="small" style="margin-top:8px"><b>Keywords from the ad found in your CV: ${esc(String(r.coverage))}%</b>${missing.length ? ` · missing: ${missing.slice(0, 10).map(esc).join(", ")}` : ""}</div>
    ${fix.length ? `<div class="small" style="margin-top:8px"><b>Gaps a rewrite can fix</b>${gapList(fix)}</div>` : ""}
    ${you.length ? `<div class="small" style="margin-top:8px"><b>Gaps only you can close</b> <span class="muted">(add the fact to your master CV, then press Write it again)</span>${gapList(you)}</div>` : ""}
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">${r.fixable ? `<button class="btn pri" data-fix="${esc(cv.id)}"><span class="ms">auto_fix_high</span>Fix these gaps</button>` : ""}
      <button class="btn ghost" data-rev="${esc(cv.id)}"><span class="ms">refresh</span>Review again</button></div>
    ${r.fixable ? `<p class="small muted" style="margin:8px 0 0">Fix these gaps rewrites your CV once (a new version: the old one is kept), then the recruiter reviews it again.</p>` : ""}</section>`;
}

async function viewApp(id) {
  const a = await api("/api/career/app?id=" + encodeURIComponent(id)); const f = a.fit || {}; const reqs = f.requirements || [];
  const tr = a.track || {}; const arts = (a.artifacts_full || []).slice().reverse();
  const isCv = a.kind === "cv", v = a.v2, g = v && v.gate;
  const pend = !!(v && v.scan.needs_data.length && !v.answered), blocked = !!(g && ["low_fit", "skipped", "needs_choice"].includes(g.status));
  const mains = arts.filter(x => x.kind === "cv" || x.kind === "pitch"), letters = arts.filter(x => x.kind === "cover_letter");
  const hasMain = mains.length > 0, applied = !!a.status && a.status !== "draft";
  const reviewed = !!(isCv && mains[0] && mains[0].review);
  const cur = !hasMain ? 1 : (isCv ? a.finished : applied) || reviewed ? 3 : 2;
  const pill = f.final != null ? `<span class="pill ${f.final >= 8.5 ? "p-hi" : f.final >= 7 ? "p-mid" : "p-lo"}">${Number(f.final).toFixed(1)} / 10</span>` : "";
  const why = blocked ? (g.status === "low_fit" ? "The fit is low for this job." : g.status === "skipped" ? "You chose to skip this job." : "Choose how to go on first.") : "";
  const step1 = isCv ? cvStep1(a, mains[0], letters[0]) : `<section class="card big"><div class="ins-h"><h3 style="margin:0">1. Check the brief</h3>${pill}</div>
      ${f.reason ? `<p style="margin:8px 0 4px">${esc(f.reason)}</p>` : ""}${f.gap ? `<p class="small muted" style="margin:0 0 10px">Main gap: ${esc(f.gap)}</p>` : ""}
      ${reqs.slice(0, 6).map(reqRow).join("")}${reqs.length > 6 ? `<details class="small"><summary>${reqs.length - 6} more requirement(s)</summary>${reqs.slice(6).map(reqRow).join("")}</details>` : ""}
      ${a.kind === "quote" && a.brief ? `<div class="small" style="margin-top:8px"><b>${esc(a.brief.objective || "")}</b><ul>${(a.brief.deliverables || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul>
        <div class="muted">Duration: ${esc(a.brief.duration_text || "not stated")} · Start: ${esc(a.brief.start_text || "not stated")} · Rate: ${esc(a.brief.stated_rate_text || "not stated (your rate €" + C.info.day_rate + " a day)")}</div></div>` : ""}
      ${g && g.warning ? `<div class="box b" style="margin-top:10px"><span class="ms">warning</span><div><b>Little experience in this field.</b> ${esc(g.warning.reason)}</div></div>` : ""}
      ${g && g.status === "low_fit" ? `<div class="box b" style="margin-top:10px"><span class="ms">trending_down</span><div><b>The fit is low.</b> ${esc(g.why)} ${pend ? "Answer the questions below: your answers can raise it." : "You can still write your CV for this job."}</div></div>
        ${pend ? "" : `<div style="margin-top:10px"><button class="btn" data-v2choice="build_anyway"><span class="ms">edit_note</span>Write it anyway</button></div>`}` : ""}
      ${g && g.status === "needs_choice" ? `<div style="margin-top:12px"><b>How do you want to go on?</b><div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:6px">
        ${g.options.map(o => `<button class="btn ${o === "build_anyway" ? "pri" : ""}" data-v2choice="${o}"><span class="ms">${CHOICE_TXT[o][0]}</span>${CHOICE_TXT[o][1]}</button>`).join("")}</div></div>` : ""}
      ${v && v.choice && !blocked ? `<div class="small muted" style="margin-top:8px">Your choice: ${esc(CHOICE_TXT[v.choice][1])}. <a href="#" id="v2Rechoose">Change</a></div>` : ""}
      ${pend ? `<div style="margin-top:12px"><b>${v.scan.needs_data.length === 1 ? "One quick question" : v.scan.needs_data.length + " quick questions"}</b> <span class="small muted">(leave one blank to leave that fact out)</span>
        ${v.scan.needs_data.map((q, i) => `<label class="small" style="display:block;margin-top:6px">${esc(q.replace(/^\[NEEDS DATA:?\s*|\]$/g, ""))}<input type="search" class="mini" data-v2q="${i}" style="width:100%"></label>`).join("")}
        <label class="small"><input type="checkbox" id="v2ToMaster"> also add my answers to my master CV</label></div>` : ""}
      ${!a.fit ? `<div class="box b" style="margin-top:10px"><span class="ms">info</span><div>The fit check for this job did not finish. Check it again before writing your CV.</div></div>
        <div style="margin-top:14px"><button class="btn pri" id="checkAgain"><span class="ms">fact_check</span>Check my fit again</button></div>` : ""}
      ${!hasMain && a.fit && pend ? `<div style="margin-top:14px"><button class="btn pri" id="saveAns"><span class="ms">save</span>Save my answers and check my fit again</button></div>` : ""}
      ${!hasMain && a.fit && !pend && !blocked ? `<div style="margin-top:14px"><button class="btn pri" id="writeMain"><span class="ms">edit_note</span>${isCv ? "Write my CV" : "Write my pitch and quote"}</button></div>` : ""}</section>`;
  const step2 = isCv ? (hasMain ? reviewHtml(mains[0]) : "") : hasMain ? `<section class="card big"><div class="ins-h"><h3 style="margin:0">2. ${isCv ? "Your CV" : "Your pitch and quote"}</h3><button class="btn" id="writeAgain"><span class="ms">refresh</span>Write it again</button></div>
      ${artCard(mains[0], true)}
      ${isCv ? (letters.length ? artCard(letters[0], false) + `<div style="margin-top:8px"><button class="btn ghost" data-doc="cover_letter"><span class="ms">refresh</span>Write the cover letter again</button></div>`
                                : `<div style="margin-top:12px"><button class="btn" data-doc="cover_letter"><span class="ms">mail</span>Write the cover letter</button></div>`) : ""}</section>` : "";
  const step3 = hasMain ? `<section class="card big"><h3 style="margin-top:0">3. ${isCv ? "Apply and finish" : "Send it"}</h3>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">${a.url ? `<a class="btn" href="${esc(a.url)}" target="_blank" rel="noopener"><span class="ms">north_east</span>Open the job ad</a>` : ""}
        ${applied ? `<span class="tag" style="color:var(--ok-ink)">✓ ${esc(STATUS_PLAIN[a.status] || a.status)}</span>`
                  : `<button class="btn" data-st="${isCv ? "applied" : "sent"}"><span class="ms">done_all</span>${isCv ? "Mark as applied" : "Mark as sent"}</button>`}
        ${isCv ? (a.finished ? `<span class="tag" style="color:var(--ok-ink)">✓ Finished</span><button class="btn ghost" data-fin="0"><span class="ms">undo</span>Reopen</button>`
                             : `<button class="btn pri" data-fin="1"><span class="ms">task_alt</span>Finished</button>`) : ""}</div>
      <p class="small muted" style="margin:8px 0 0">${isCv ? "Mark as applied puts the job in your Applied Tracker. <b>Finished</b> moves this CV to the Finished list in My CVs and letters (nothing is deleted)." : "Tracked as freelance work in your Applied Tracker."}</p></section>` : "";
  const older = arts.filter(x => x !== mains[0] && x !== letters[0]);
  const more = `<details class="card"><summary><b>More options</b> <span class="small muted">· profile, language, AI Brain, the detailed fit, notes${older.length ? ", older versions" : ""}</span></summary>
      <div class="small" style="margin:12px 0 8px">Lead with this profile:
        <select id="apTrack" aria-label="Profile to lead with">${(C.info.tracks || []).map(t => `<option value="${esc(t.profile)}" ${t.profile === tr.chosen ? "selected" : ""}>${esc(t.track)}</option>`).join("")}</select></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"><span class="small muted">Language</span>
        <select id="apLang" aria-label="Language"><option value="${esc(a.lang || "en")}">${(a.lang || "en") === "fr" ? "French" : "English"} (the ad's language)</option><option value="en">English</option><option value="fr">French</option><option value="both">Both</option></select>
        <span class="small muted">AI Brain</span>${modelSel("apModel", a.model && a.model !== "claude-desktop" ? a.model : C.info.default_model)}
        ${isCv ? `<label class="small"><input type="checkbox" id="apMark" ${C.info.mark_applied_on_save ? "checked" : ""}> mark the job applied when a CV or letter is saved</label>` : ""}</div>
      ${isCv ? `<h3 style="margin:16px 0 6px">The detailed fit</h3>${v2Detail(a)}` : ""}
      <h3 style="margin:16px 0 6px">Where it stands</h3>
      <div style="display:flex;gap:8px;flex-wrap:wrap">${STATUSES[a.kind].map(s => `<button class="chip ${a.status === s ? "on" : ""}" data-st="${s}">${esc(STATUS_PLAIN[s] || s)}</button>`).join("")}</div>
      <h3 style="margin:16px 0 6px">Notes</h3><div style="display:flex;gap:8px"><select id="nKind" aria-label="Kind of note"><option value="note">note</option><option value="call">call</option><option value="interview">interview</option><option value="follow_up">follow-up</option></select>
        <input type="search" id="nText" placeholder="Add a note (kept, never overwritten)" aria-label="Note" style="flex:1"><button class="btn" id="nGo">Add</button></div>
      ${(a.notes || []).map(n => `<div class="small" style="padding:6px 0;border-bottom:1px solid var(--line)"><span class="mono muted">${esc(n.ts.slice(0, 16).replace("T", " "))}</span> <span class="tag">${esc(n.kind.replace("_", "-"))}</span> ${esc(n.text)}</div>`).join("")}
      ${older.length ? `<h3 style="margin:16px 0 6px">Older versions</h3>${older.map(x => artCard(x, false)).join("")}` : ""}</details>`;
  $("#view").innerHTML = `
  <div class="ins-h" style="margin-bottom:12px"><div><a class="small" href="#/build">← My CVs and letters</a>${a.job_id ? ` · <a class="small" href="#/job/${esc(a.job_id)}">the job</a>` : ""}
    <h1 style="margin:4px 0 0">${esc(niceCompany(a.company) || "—")} <span class="muted" style="font-weight:400">· ${esc(a.title || "")}</span></h1></div>${spendLine()}</div>
  ${cvSteps(a.kind, cur, isCv ? [hasMain, reviewed, !!a.finished] : [hasMain, applied, applied])}
  <div id="taskSlot"></div>
  ${step1}${step2}${step3}${more}`;
  const reload = () => viewApp(id);
  const lang = () => $("#apLang")?.value || a.lang || "en", model = () => $("#apModel")?.value;
  const run = async (path, body) => { const t = await post("/api/career/" + path, body); if (t.busy) return toast("Something else is still running: wait for it to finish"); follow(() => { cinfo(); reload(); }); };
  const saveAnswers = async () => {
    const qs = v.scan.needs_data, answers = {}; $$("[data-v2q]").forEach(el => answers[qs[+el.dataset.v2q]] = el.value);
    await post("/api/career/v2/answers", {app_id: id, answers, add_to_master: !!$("#v2ToMaster")?.checked});
  };
  const writeMain = async () => {                       // Lite 2.0.4: a CV is written at once (no fit check first)
    if (isCv) return run("quick", {app_id: id, lang: lang() === "both" ? null : lang(), model: model()});
    return run("write", {app_id: id, doc: "pitch", model: model(), lang: lang()});
  };
  $$("[data-rev]").forEach(b => b.onclick = () => run("v2/review", {art_id: b.dataset.rev}));
  $$("[data-fix]").forEach(b => b.onclick = () => run("v2/fix", {art_id: b.dataset.fix}));
  $("#writeMain") && ($("#writeMain").onclick = writeMain);
  $("#saveAns") && ($("#saveAns").onclick = async () => { await saveAnswers(); toast("Answers saved: checking your fit again"); run("v2/scan", {app_id: id}); });
  $("#checkAgain") && ($("#checkAgain").onclick = async () => {
    const t = await post("/api/career/start", {kind: a.kind, text: a.source_text || "", company: a.company || "", title: a.title || "", url: a.url || "",
                                                job_id: a.job_id || "", lang: "auto", model: C.info.default_model});
    if (t.busy) return toast("Something else is still running: wait for it to finish");
    follow(r => location.hash = "#/build/app:" + r.app_id); });
  $("#writeAgain") && ($("#writeAgain").onclick = writeMain);
  $$("[data-doc]").forEach(b => b.onclick = () => run("write", {app_id: id, doc: b.dataset.doc, model: model(), lang: lang()}));
  $("#v2Scan") && ($("#v2Scan").onclick = () => run("v2/scan", {app_id: id}));
  $("#v2Hm") && ($("#v2Hm").onclick = () => run("v2/hm", {app_id: id}));
  $$("[data-v2choice]").forEach(b => b.onclick = async () => { await post("/api/career/v2/choice", {app_id: id, choice: b.dataset.v2choice}); if (b.dataset.v2choice === "hm_first") run("v2/hm", {app_id: id}); else reload(); });
  $("#v2Rechoose") && ($("#v2Rechoose").onclick = async e => { e.preventDefault(); await post("/api/career/v2/choice", {app_id: id, choice: "build_anyway"}); reload(); });
  $("#apMark") && ($("#apMark").onchange = async e => { await post("/api/settings", {mark_applied_on_save: e.target.checked}); C.info.mark_applied_on_save = e.target.checked; toast(e.target.checked ? "A saved CV marks its job applied" : "Saving a CV no longer changes the job"); });
  $("#apTrack").onchange = async e => { await post("/api/career/track", {app_id: id, profile: e.target.value}); toast("Profile changed"); };
  $$("[data-pdf]").forEach(b => b.onclick = async () => { await post("/api/career/pdf", {art_id: b.dataset.pdf}); follow(reload); });
  $$("[data-fin]").forEach(b => b.onclick = async () => {          // Finished / Reopen (owner 1 Dec 2026)
    try { await post("/api/career/finish", {app_id: id, finished: b.dataset.fin === "1"}); toast(b.dataset.fin === "1" ? "Finished: moved to the Finished list" : "Back in progress"); reload(); }
    catch (e) { toast("Could not change it: " + e.message); } });
  $$("[data-delart]").forEach(b => b.onclick = async () => {        // owner 1 Dec 2026: old CVs can be deleted
    if (!confirm("Delete this version? Its Word and PDF files are deleted too. This cannot be undone.")) return;
    try { await post("/api/career/delete", {art_id: b.dataset.delart}); toast("Deleted"); reload(); } catch (e) { toast("Could not delete it: " + e.message); } });
  $$("[data-st]").forEach(b => b.onclick = async () => { try { await post("/api/career/status", {app_id: id, status: b.dataset.st}); toast(STATUS_PLAIN[b.dataset.st] || b.dataset.st); reload(); } catch (e) { toast(e.message); } });
  $("#nGo").onclick = async () => { const t = $("#nText").value.trim(); if (!t) return; await post("/api/career/note", {target_id: id, text: t, kind: $("#nKind").value}); reload(); };
  const qb = $("#qGo"); if (qb) qb.onclick = async () => {
    const art = arts.find(x => x.id === qb.dataset.art);
    const phases = art.content.phases.map((p, i) => ({...p, name: $(`[data-ph="${i}"]`).value, days: $(`[data-pd="${i}"]`).value}));
    await post("/api/career/quote", {art_id: art.id, rate: $("#qRate").value, discount_pct: $("#qDisc").value, phases}); toast("Quote worked out again, Word file updated"); reload(); };
  follow(() => {});
}

/* ===================== Master CV box */
async function viewMaster() {
  try { await cinfo(); } catch (e) {          // no master CV yet: the upload card is the whole page
    $("#view").innerHTML = `<div class="ins-h" style="margin-bottom:12px"><h1 style="margin:0">Master CV</h1></div><div id="cvSlot"></div>`;
    return renderCvCard($("#cvSlot"), viewMaster);
  }
  const m = C.info.master; const blocks = await api("/api/career/master/blocks");
  $("#view").innerHTML = `
  <div class="ins-h" style="margin-bottom:12px"><h1 style="margin:0">Master CV</h1><span class="mono muted">${esc(m.file)} · v${esc(m.version)} · ${m.rules} standing rules</span></div>
  <div id="cvSlot"></div>
  ${m.issues.length ? `<div class="box b" style="margin-bottom:12px"><span class="ms">info</span><div>${m.issues.map(esc).join("<br>")}</div></div>` : ""}
  <section class="card big"><div style="display:flex;gap:8px;margin-bottom:12px">${["add", "update", "rule"].map(k => `<button class="chip ${(C.mm || "add") === k ? "on" : ""}" data-mm="${k}">${{add: "Add facts", update: "Update a block", rule: "Add a rule"}[k]}</button>`).join("")}</div>
    <div id="mmBody"></div></section>
  <section class="card"><h3>Master CV Builder</h3><p class="small muted" style="margin-top:0">Build or improve your master CV in any AI chat (Claude, ChatGPT, Gemini...): download the blank builder, paste it as your first message, answer the questions, type SHOW MASTER, and upload the file it gives you with <b>Upload your CV</b> above.</p>
    <a class="btn" href="/api/master-cv/prompt" download><span class="ms">download</span>Download the blank Master CV Builder</a></section>
  <section class="card"><h3>Daily matching</h3><p class="small muted" style="margin-top:0">Every save creates a new version file (the old one is kept) and CVs use it at once. The daily job search keeps its current CV text until you press this, so your daily scores never move by surprise.</p>
    <button class="btn" id="mmDaily"><span class="ms">sync</span>Use the newest version for daily matching</button></section>`;
  const body = $("#mmBody"); const mode = C.mm || "add";
  const done = r => { toast("Saved as " + r.file); const w = r.warnings || [];
    body.insertAdjacentHTML("afterbegin", `<div class="box ${w.length ? "b" : "g"}" style="margin-bottom:10px"><span class="ms">${w.length ? "warning" : "check_circle"}</span><div>Saved as <b>${esc(r.file)}</b> (previous: ${esc(r.previous)}).${w.length ? "<br>Rule warnings: " + w.map(x => esc(x.why)).join("<br>") : ""}</div></div>`); cinfo(); };
  if (mode === "add") {
    body.innerHTML = `<input type="search" id="mTitle" placeholder="Title, e.g. Finance and controls at Acme Ltd" style="width:100%;margin-bottom:8px">
      <textarea id="mText" style="min-height:180px" placeholder="- 208 monthly closes and P&L reports, 18 financial years closed&#10;- 8 controls managed end to end: 3 tax, 3 customs, 2 URSSAF"></textarea>
      <button class="btn pri" id="mGo" style="margin-top:8px"><span class="ms">add</span>Add to the master</button>`;
    $("#mGo").onclick = async () => { try { done(await post("/api/career/master/add", {title: $("#mTitle").value, text: $("#mText").value})); } catch (e) { toast(e.message); } };
  } else if (mode === "update") {
    body.innerHTML = `<input type="search" id="mSearch" placeholder="Search blocks (e.g. a company, a number, a skill)" style="width:100%">
      <div id="mList" style="max-height:260px;overflow:auto;margin:8px 0"></div><div id="mEdit"></div>`;
    const list = () => { const q = $("#mSearch").value.toLowerCase();
      $("#mList").innerHTML = blocks.filter(b => !q || (b.title + " " + b.text).toLowerCase().includes(q)).slice(0, 60).map(b =>
        `<div class="small click" data-bk="${b.key}" style="padding:6px;border-bottom:1px solid var(--line);cursor:pointer"><b>${esc(b.title)}</b> <span class="muted">${esc(b.section)}${b.evidence ? "" : " · not used as facts"}</span></div>`).join("");
      $$("[data-bk]").forEach(el => el.onclick = () => { const b = blocks.find(x => x.key === el.dataset.bk);
        $("#mEdit").innerHTML = `<div class="small"><b>${esc(b.title)}</b></div><textarea id="mBlk" style="min-height:220px">${esc(b.text)}</textarea>
          <button class="btn pri" id="mSave" style="margin-top:8px"><span class="ms">save</span>Save as a new version</button>`;
        $("#mSave").onclick = async () => { try { done(await post("/api/career/master/update", {key: b.key, text: $("#mBlk").value})); } catch (e) { toast(e.message); } }; }); };
    $("#mSearch").oninput = list; list();
  } else {
    body.innerHTML = `<textarea id="mRule" placeholder="e.g. Never call yourself 'Managing Director' unless the posting is for that level."></textarea>
      <p class="small muted">Rules are given to every writer and checked by Jev against every document from now on.</p><button class="btn pri" id="mRGo"><span class="ms">gavel</span>Add the rule</button>`;
    $("#mRGo").onclick = async () => { try { done(await post("/api/career/master/rule", {text: $("#mRule").value})); } catch (e) { toast(e.message); } };
  }
  $$("[data-mm]").forEach(b => b.onclick = () => { C.mm = b.dataset.mm; viewMaster(); });
  $("#mmDaily").onclick = async () => { const r = await post("/api/career/master/use_daily", {}); toast("Daily matching now uses " + r.file); };
  await renderCvCard($("#cvSlot"), viewMaster, {compact: true});
}
