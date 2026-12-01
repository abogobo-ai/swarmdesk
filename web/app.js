async function jget(url) { const r = await fetch(url); return r.json(); }
async function jpost(url, body) {
  const r = await fetch(url, { method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}) });
  return r.json();
}
const esc = s => String(s ?? "").replace(/[&<>"]/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function refresh() {
  const health = await jget("/api/health");
  document.getElementById("badges").innerHTML =
    `<span>platform: ${esc(health.platform_mode)}</span>` +
    (health.inference_provider === "mock"
      ? `<span class="mock">inference: MOCK (offline demo engine)</span>`
      : `<span>inference: ${esc(health.inference_provider)}</span>`);

  const { tickets } = await jget("/api/tickets");
  document.getElementById("tickets").innerHTML = tickets.length
    ? tickets.map(t => `
      <div class="ticket">
        <div><strong>${esc(t.subject)}</strong>
          <span class="status ${esc(t.status)}">${esc(t.status)}</span></div>
        <div class="meta">${esc(t.category || "—")} · priority
          ${esc(t.priority || "—")} · ${esc(t.requester)} ·
          trace ${esc(t.trace_id || "—")}</div>
        ${t.draft ? `<pre>${esc(t.draft)}</pre>
          ${t.status === "ready"
            ? `<button onclick="approve('${t.id}')">Approve &amp; send</button>`
            : ""}` : ""}
      </div>`).join("")
    : "No tickets yet — submit one or load the demo set.";

  const { feed } = await jget("/api/feed");
  document.getElementById("feed").innerHTML = feed.length
    ? feed.slice(0, 30).map(e => `
      <div class="feed-item"><span class="who">${esc(e.sender)} →
        ${esc(e.recipient)}</span> · ${esc(e.kind)} ·
        trace ${esc(e.trace_id)}</div>`).join("")
    : "No agent traffic yet.";
}

async function approve(id) {
  await jpost(`/api/tickets/${id}/approve`);
  refresh();
}

document.getElementById("ticket-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  await jpost("/api/tickets", {
    subject: document.getElementById("f-subject").value,
    requester: document.getElementById("f-requester").value,
    body: document.getElementById("f-body").value,
  });
  ev.target.reset();
  refresh();
});
document.getElementById("seed-btn").addEventListener("click", async () => {
  await jpost("/api/demo/seed");
  refresh();
});

refresh();
