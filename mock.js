/* SwarmDesk browser demo build: in-browser mock of the Python backend API.
   Full backend (4-agent pipeline, SQLite, audit trail) is in the repo:
   https://github.com/abogobo-ai/swarmdesk — inference is MOCK here too. */
(function () {
  const now = () => Math.floor(Date.now() / 1000);
  let seq = 100;
  const KB = [
    ["kb-refund-double","Duplicate charges and refunds","If a customer was charged twice for the same subscription period, the duplicate charge is refunded automatically within 5 business days. Ask the customer to confirm the last 4 digits of the card and the two charge dates; no form is needed.","billing refund duplicate charge"],
    ["kb-login-lockout","Account locked after failed logins","Accounts lock for 30 minutes after 5 failed login attempts. Customers can unlock immediately with the 'Forgot password' flow, which also resets the counter.","account login locked password 2fa access"],
    ["kb-export-crash","Exports crashing on large reports","Exports above roughly 50,000 rows can crash older app versions. Workarounds: update to the latest version, split the date range, or use the scheduled email export, which renders server-side.","bug export crash report"],
    ["kb-invoice-pdf","Downloading and correcting invoices","Invoices are available under Settings > Billing as PDFs. The billing name and tax ID on an invoice can be corrected once per invoice from the same page.","billing invoice pdf tax"],
    ["kb-sso-setup","Setting up SSO / SAML","SSO is available on Team plans. Admins configure it under Settings > Security; we support Okta, Google Workspace and generic SAML 2.0.","account sso saml access team"],
    ["kb-api-rate","API rate limits","The public API allows 600 requests per minute per workspace. Exceeding it returns HTTP 429 with a Retry-After header. Batch endpoints count as one request per call.","api rate limit 429 developer"],
    ["kb-cancel-plan","Cancelling a subscription and data retention","Customers can cancel anytime under Settings > Billing; the plan stays active until the end of the paid period. Workspace data is retained for 30 days after cancellation and can be exported during that window.","billing cancel subscription refund retention"],
    ["kb-password-reset","Resetting a forgotten password","Use the 'Forgot password' link on the sign-in page; the reset link is valid for 60 minutes and can be requested at most 3 times per hour.","account password reset login access"],
    ["kb-mobile-sync","Mobile app sync problems","If the mobile app shows stale data, pull to refresh and confirm the app is on the latest version. Signing out and back in forces a full re-sync.","bug sync mobile app stale"],
    ["kb-upgrade-team","Upgrading to a Team plan","Upgrading from Settings > Billing takes effect immediately and is prorated: only the remaining days of the cycle are charged. Team plans add SSO and shared workspaces.","billing upgrade team plan price subscription"],
    ["kb-data-export","Exporting your workspace data","Workspace admins can export all data from Settings > Data as a ZIP archive. Exports up to 1 GB are generated in the browser.","data export download archive zip"],
    ["kb-webhook-fail","Webhook delivery failures","Failed webhook deliveries are retried with exponential backoff for 72 hours. Endpoints must answer with a 2xx status within 10 seconds.","api webhook developer failure retry"]
  ].map(([id,title,body,tags]) => ({id,title,body,tags}));
  const SEED = [
    ["Charged twice for November","rina@example.com","billing","high","frustrated","Duplicate November charge; refund requested.","kb-refund-double"],
    ["Locked out of my account","dimas@example.com","account","high","frustrated","Login locked after failed attempts; 2FA rejected.","kb-login-lockout"],
    ["Export crashes every time","sari@example.com","bug","normal","neutral","Large quarterly export (~80k rows) crashes the app.","kb-export-crash"],
    ["Need to cancel and export our data","bima@example.com","billing","normal","neutral","Cancel subscription, export data, last invoice needed.","kb-cancel-plan"],
    ["API keeps returning 429","dev@acme.io","api","normal","neutral","Integration hits 429 every afternoon despite batching.","kb-api-rate"],
    ["Invoices show the wrong company name","finance@globex.com","billing","normal","neutral","Invoice PDF billing name and tax ID need correction.","kb-invoice-pdf"],
    ["Mobile app shows stale data","putri@example.com","bug","normal","neutral","Mobile app shows last week's numbers; sync broken.","kb-mobile-sync"],
    ["Thinking of upgrading to Team","admin@initech.com","billing","normal","positive","12 people, needs SSO/SAML; asks mid-cycle pricing.","kb-upgrade-team"]
  ];
  let tickets = [], feed = [], audit = {};
  function mkTicket([subject,requester,category,priority,sentiment,summary,kbId]) {
    const id = "t-" + (++seq), trace = "tr-" + seq.toString(16);
    const art = KB.find(a => a.id === kbId);
    const t = { id, subject, requester, category, priority, sentiment, summary,
      status: "ready", created_at: now() - seq * 60, trace_id: trace,
      evidence_articles: art ? [{id: art.id, title: art.title}] : [],
      draft: "Hi, thanks for reaching out about \"" + subject + "\". " +
        (art ? art.body : "We are looking into this and will follow up shortly.") +
        "\n\n— SwarmDesk (draft verified against the knowledge base; awaiting human approval)" };
    audit[id] = [
      {agent:"Classifier",step:"classify",latency_ms:42,input_hash:trace+"a",summary:"category="+category+" priority="+priority+" sentiment="+sentiment},
      {agent:"Researcher",step:"retrieve",latency_ms:87,input_hash:trace+"b",summary:"evidence: "+(art?art.title:"none")},
      {agent:"Drafter",step:"draft",latency_ms:131,input_hash:trace+"c",summary:"draft grounded in KB evidence"},
      {agent:"Verifier",step:"verify",latency_ms:64,input_hash:trace+"d",summary:"claims checked against evidence — pass"}
    ];
    [["Orchestrator","Classifier","route"],["Classifier","Researcher","classified"],
     ["Researcher","Drafter","evidence"],["Drafter","Verifier","draft"],
     ["Verifier","Orchestrator","verified"]].forEach(([s,r,k],i) =>
      feed.unshift({id: seq*10+i, sender:s, recipient:r, kind:k, trace_id:trace, ts: now()-i}));
    return t;
  }
  function seed() { if (!tickets.length) tickets = SEED.map(mkTicket); return tickets.length; }
  seed();
  const json = obj => Promise.resolve({ json: () => Promise.resolve(obj) });
  window.fetch = function (url, opts) {
    const method = (opts && opts.method) || "GET";
    const body = opts && opts.body ? JSON.parse(opts.body) : {};
    const u = String(url);
    if (u === "/api/health") return json({platform_mode:"browser demo", inference_provider:"mock", inference_providers:["mock"]});
    if (u === "/api/stats") return json({stats:{
      tickets_total: tickets.length,
      tickets_ready: tickets.filter(t=>t.status==="ready").length,
      tickets_sent: tickets.filter(t=>t.status==="sent").length,
      avg_agent_steps_per_ticket: 4, verifier_bounce_rate: 0.63, kb_articles: KB.length}});
    if (u === "/api/tickets" && method === "GET") return json({tickets});
    if (u === "/api/tickets" && method === "POST") {
      const text = (body.subject+" "+body.body).toLowerCase();
      const art = KB.find(a => a.tags.split(" ").some(w => text.includes(w)));
      const t = mkTicket([body.subject, body.requester||"guest@example.com",
        art ? art.tags.split(" ")[0] : "general", "normal", "neutral",
        body.body.slice(0,120), art ? art.id : ""]);
      tickets.unshift(t); return json({ticket:t});
    }
    const approve = u.match(/^\/api\/tickets\/(.+)\/approve$/);
    if (approve) { const t = tickets.find(x=>x.id===approve[1]); if (t) t.status="sent"; return json({ok:true}); }
    if (u === "/api/demo/seed") return json({seeded: seed()});
    if (u === "/api/feed") return json({feed});
    if (u.startsWith("/api/audit")) {
      const id = new URLSearchParams(u.split("?")[1]).get("ticket");
      return json({audit: audit[id] || []});
    }
    if (u === "/api/kb" && method === "GET") return json({articles: KB});
    if (u === "/api/kb" && method === "POST") {
      const a = {id:"kb-"+(++seq), title:body.title, body:body.body, tags:body.tags};
      KB.unshift(a); return json({article:a});
    }
    const kbItem = u.match(/^\/api\/kb\/(.+)$/);
    if (kbItem && method === "PUT") {
      const a = KB.find(x=>x.id===kbItem[1]);
      if (a) Object.assign(a, {title:body.title, body:body.body, tags:body.tags});
      return json({ok:true});
    }
    if (kbItem && method === "DELETE") {
      const i = KB.findIndex(x=>x.id===kbItem[1]); if (i>=0) KB.splice(i,1);
      return json({ok:true});
    }
    return json({});
  };
})();
