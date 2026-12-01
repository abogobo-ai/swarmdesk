async function jget(url) { const r = await fetch(url); return r.json(); }
async function jreq(method, url, body) {
  const r = await fetch(url, { method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined });
  return r.json();
}
const esc = s => String(s ?? "").replace(/[&<>"]/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/* ---------------- tabs ---------------- */
document.querySelectorAll(".tab").forEach(btn =>
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    document.querySelectorAll(".tabpage").forEach(p => p.classList.add("hidden"));
    document.getElementById("tab-" + btn.dataset.tab).classList.remove("hidden");
    if (btn.dataset.tab === "kb") refreshKb();
  }));

/* ---------------- dashboard ---------------- */
const SLA_HOURS = { high: 4, normal: 24 };
function slaText(t) {
  if (t.status === "sent") return "sent";
  const hrs = SLA_HOURS[t.priority] || 24;
  const due = t.created_at + hrs * 3600;
  const left = due - Date.now() / 1000;
  if (left < 0) return `SLA ${hrs}h — overdue`;
  return `SLA ${hrs}h — ${(left / 3600).toFixed(1)}h left`;
}

async function refreshStats() {
  const { stats } = await jget("/api/stats");
  const set = (id, v) => document.getElementById(id).textContent = v;
  set("st-total", stats.tickets_total);
  set("st-ready", stats.tickets_ready);
  set("st-sent", stats.tickets_sent);
  set("st-steps", stats.avg_agent_steps_per_ticket);
  set("st-bounce", Math.round(stats.verifier_bounce_rate * 100) + "%");
  set("st-kb", stats.kb_articles);
}

async function refreshTickets() {
  const { tickets } = await jget("/api/tickets");
  document.getElementById("tickets").innerHTML = tickets.length
    ? tickets.map(t => `
      <div class="ticket">
        <div><strong>${esc(t.subject)}</strong>
          <span class="status ${esc(t.status)}">${esc(t.status)}</span></div>
        <div class="meta">
          <span class="chip">${esc(t.category || "—")}</span>
          <span class="chip">priority ${esc(t.priority || "—")}</span>
          <span class="chip">${esc(t.sentiment || "—")}</span>
          <span class="chip sla">${esc(slaText(t))}</span>
          <span class="who">${esc(t.requester)}</span> · trace ${esc(t.trace_id || "—")}
        </div>
        ${t.summary ? `<div class="summary">${esc(t.summary)}</div>` : ""}
        ${(t.evidence_articles || []).length ? `<div class="meta">Evidence: ${
          t.evidence_articles.map(a =>
            `<span class="chip ev">${esc(a.title)}</span>`).join(" ")}</div>` : ""}
        ${t.draft ? `<pre>${esc(t.draft)}</pre>` : ""}
        <div class="row">
          ${t.status === "ready"
            ? `<button onclick="approve('${t.id}')">Approve &amp; send</button>` : ""}
          <button class="secondary" onclick="toggleAudit('${t.id}')">Audit trail</button>
        </div>
        <div id="audit-${t.id}" class="audit hidden"></div>
      </div>`).join("")
    : "No tickets yet — submit one or load the demo set.";
}

let lastFeedId = null;
async function refreshFeed() {
  const { feed } = await jget("/api/feed");
  const top = feed.length ? feed[0].id : null;
  if (top === lastFeedId) return;
  lastFeedId = top;
  document.getElementById("feed").innerHTML = feed.length
    ? feed.slice(0, 40).map(e => `
      <div class="feed-item ${e.kind === "revise" ? "revise" : ""}">
        <span class="who">${esc(e.sender)} → ${esc(e.recipient)}</span>
        · ${esc(e.kind)} · trace ${esc(e.trace_id)}
        <span class="ts">${new Date(e.ts * 1000).toLocaleTimeString()}</span>
      </div>`).join("")
    : "No agent traffic yet.";
}

async function refresh() {
  const health = await jget("/api/health");
  document.getElementById("badges").innerHTML =
    `<span>platform: ${esc(health.platform_mode)}</span>` +
    (health.inference_provider === "mock"
      ? `<span class="mock">inference: MOCK (offline demo engine)</span>`
      : `<span>inference: ${esc(health.inference_providers.join(" → "))} (mock fallback)</span>`);
  await Promise.all([refreshStats(), refreshTickets(), refreshFeed()]);
}

async function approve(id) {
  await jreq("POST", `/api/tickets/${id}/approve`);
  refresh();
}

async function toggleAudit(id) {
  const box = document.getElementById("audit-" + id);
  if (!box.classList.contains("hidden")) { box.classList.add("hidden"); return; }
  const { audit } = await jget(`/api/audit?ticket=${id}`);
  box.innerHTML = audit.length
    ? audit.slice().reverse().map(a => `
      <div class="audit-row"><strong>${esc(a.agent)}</strong> · ${esc(a.step)}
        · ${a.latency_ms} ms · input #${esc(a.input_hash)}
        <span class="summary">${esc(a.summary || "")}</span></div>`).join("")
    : "No audit rows for this ticket.";
  box.classList.remove("hidden");
}

document.getElementById("ticket-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  await jreq("POST", "/api/tickets", {
    subject: document.getElementById("f-subject").value,
    requester: document.getElementById("f-requester").value,
    body: document.getElementById("f-body").value,
  });
  ev.target.reset();
  refresh();
});
document.getElementById("seed-btn").addEventListener("click", async () => {
  await jreq("POST", "/api/demo/seed");
  refresh();
});

/* ---------------- knowledge base ---------------- */
async function refreshKb() {
  const { articles } = await jget("/api/kb");
  document.getElementById("kb-list").innerHTML = articles.length
    ? articles.map(a => `
      <div class="kb-item">
        <div><strong>${esc(a.title)}</strong>
          <span class="meta">${esc(a.id)} · tags: ${esc(a.tags || "—")}</span></div>
        <p>${esc(a.body)}</p>
        <div class="row">
          <button class="secondary" onclick='editKb(${JSON.stringify(a.id)})'>Edit</button>
          <button class="danger" onclick='deleteKb(${JSON.stringify(a.id)})'>Delete</button>
        </div>
      </div>`).join("")
    : "Knowledge base is empty.";
}

let kbCache = {};
async function editKb(id) {
  const { articles } = await jget("/api/kb");
  const a = articles.find(x => x.id === id);
  if (!a) return;
  document.getElementById("kb-id").value = a.id;
  document.getElementById("kb-title").value = a.title;
  document.getElementById("kb-tags").value = a.tags;
  document.getElementById("kb-body").value = a.body;
  document.getElementById("kb-form-title").textContent = "Edit article — " + a.id;
  document.getElementById("kb-cancel").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}
async function deleteKb(id) {
  if (!confirm("Delete article " + id + "?")) return;
  await jreq("DELETE", `/api/kb/${id}`);
  refreshKb(); refreshStats();
}
document.getElementById("kb-cancel").addEventListener("click", () => {
  document.getElementById("kb-form").reset();
  document.getElementById("kb-id").value = "";
  document.getElementById("kb-form-title").textContent = "Add article";
  document.getElementById("kb-cancel").classList.add("hidden");
});
document.getElementById("kb-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  const id = document.getElementById("kb-id").value;
  const payload = {
    title: document.getElementById("kb-title").value,
    tags: document.getElementById("kb-tags").value,
    body: document.getElementById("kb-body").value,
  };
  if (id) await jreq("PUT", `/api/kb/${id}`, payload);
  else await jreq("POST", "/api/kb", payload);
  document.getElementById("kb-cancel").click();
  refreshKb(); refreshStats();
});

/* ---------------- boot + live polling ---------------- */
refresh();
setInterval(() => { refreshFeed(); refreshStats(); }, 3000);
