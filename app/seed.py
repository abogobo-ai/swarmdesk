"""Seed data — knowledge base articles and demo tickets.

The KB is seeded ONCE, when the articles table is empty, so articles
a user adds or edits through the UI are never overwritten by a server
restart. Demo tickets are created on demand via POST /api/demo/seed.
"""
from .smartdb import SmartDatabase

KB = [
    ("kb-refund-double", "Duplicate charges and refunds",
     "If a customer was charged twice for the same subscription period, "
     "the duplicate charge is refunded automatically within 5 business "
     "days. Ask the customer to confirm the last 4 digits of the card "
     "and the two charge dates; no form is needed. Refunds appear as a "
     "separate credit, not as an edit to the original charge.",
     "billing refund duplicate charge"),
    ("kb-login-lockout", "Account locked after failed logins",
     "Accounts lock for 30 minutes after 5 failed login attempts. "
     "Customers can unlock immediately with the 'Forgot password' flow, "
     "which also resets the counter. If 2FA codes are rejected, check "
     "that the device clock is set to automatic — TOTP codes drift "
     "with manual clocks.",
     "account login locked password 2fa access"),
    ("kb-export-crash", "Exports crashing on large reports",
     "Exports above roughly 50,000 rows can crash older app versions. "
     "Workarounds: update to the latest version, split the date range, "
     "or use the scheduled email export, which renders server-side. "
     "Engineering shipped a fix in v2.4; crashes on v2.4+ should be "
     "escalated as bugs with the report size attached.",
     "bug export crash report"),
    ("kb-invoice-pdf", "Downloading and correcting invoices",
     "Invoices are available under Settings > Billing as PDFs. The "
     "billing name and tax ID on an invoice can be corrected once per "
     "invoice from the same page; corrections re-issue the PDF and "
     "keep the original number.",
     "billing invoice pdf tax"),
    ("kb-sso-setup", "Setting up SSO / SAML",
     "SSO is available on Team plans. Admins configure it under "
     "Settings > Security; we support Okta, Google Workspace and "
     "generic SAML 2.0. Enforcing SSO does not sign out existing "
     "sessions until they expire.",
     "account sso saml access team"),
    ("kb-api-rate", "API rate limits",
     "The public API allows 600 requests per minute per workspace. "
     "Exceeding it returns HTTP 429 with a Retry-After header. Batch "
     "endpoints count as one request per call, not per item.",
     "api rate limit 429 developer"),
    ("kb-cancel-plan", "Cancelling a subscription and data retention",
     "Customers can cancel anytime under Settings > Billing; the plan "
     "stays active until the end of the paid period and no further "
     "charges are made. Workspace data is retained for 30 days after "
     "cancellation and can be exported during that window; after 30 "
     "days it is permanently deleted. Annual plans cancelled within "
     "the first 14 days are refunded in full.",
     "billing cancel subscription refund retention"),
    ("kb-password-reset", "Resetting a forgotten password",
     "Use the 'Forgot password' link on the sign-in page; the reset "
     "link is valid for 60 minutes and can be requested at most 3 "
     "times per hour. If the email does not arrive, check spam and "
     "confirm the address on the account. Support cannot set a "
     "password manually for a customer.",
     "account password reset login access"),
    ("kb-mobile-sync", "Mobile app sync problems",
     "If the mobile app shows stale data, pull to refresh and confirm "
     "the app is on the latest version. Background sync pauses when "
     "the OS battery saver is on. Signing out and back in forces a "
     "full re-sync; unsynced offline changes are uploaded first and "
     "are not lost.",
     "bug sync mobile app stale"),
    ("kb-upgrade-team", "Upgrading to a Team plan",
     "Upgrading from Settings > Billing takes effect immediately and "
     "is prorated: only the remaining days of the cycle are charged. "
     "Team plans add SSO, shared workspaces and priority support. "
     "Downgrading is possible at the next renewal date only.",
     "billing upgrade team plan price subscription"),
    ("kb-data-export", "Exporting your workspace data",
     "Workspace admins can export all data (projects, comments, "
     "files metadata) from Settings > Data as a ZIP archive. Exports "
     "up to 1 GB are generated in the browser; larger exports are "
     "prepared server-side and delivered by an email download link "
     "within 24 hours.",
     "data export download archive zip"),
    ("kb-webhook-fail", "Webhook delivery failures",
     "Failed webhook deliveries are retried with exponential backoff "
     "for 72 hours and then marked failed. Every delivery attempt, "
     "including the response status and body, is visible under "
     "Settings > Developers > Webhooks. Endpoints must answer with a "
     "2xx status within 10 seconds.",
     "api webhook developer failure retry"),
]

DEMO_TICKETS = [
    ("Charged twice for November",
     "Hi, my card was charged twice for the November subscription and "
     "I want a refund for the duplicate. This is urgent, the amount is "
     "not small for us.", "rina@example.com"),
    ("Locked out of my account",
     "I entered my password wrong a few times and now I can't login at "
     "all. The 2FA codes are also being rejected. Please help me get "
     "back in.", "dimas@example.com"),
    ("Export crashes every time",
     "Every time I export our quarterly report the app crashes. The "
     "report is large, maybe 80k rows. We're on the latest version as "
     "far as I know.", "sari@example.com"),
    ("Need to cancel and export our data",
     "We are closing our workspace next month. How do I cancel the "
     "subscription, and can I still export our data after cancelling? "
     "I need the invoice for the last period too.",
     "bima@example.com"),
    ("API keeps returning 429",
     "Our integration gets HTTP 429 errors every afternoon even "
     "though we batch our calls. What is the actual rate limit and "
     "does the batch endpoint count differently?", "dev@acme.io"),
    ("Invoices show the wrong company name",
     "The billing name on our invoice PDF is our old company name. "
     "Can the invoice be corrected and re-issued with the new tax ID "
     "as well?", "finance@globex.com"),
    ("Mobile app shows stale data",
     "The mobile app keeps showing last week's numbers while the web "
     "version is correct. Sync seems broken on my phone, is there a "
     "way to force it?", "putri@example.com"),
    ("Thinking of upgrading to Team",
     "We are 12 people now and need SSO. If we upgrade to the Team "
     "plan mid-cycle, how is the price charged? Also, can we set up "
     "SAML with Google Workspace?", "admin@initech.com"),
]


def seed(db: SmartDatabase) -> None:
    """Seed the KB only when it is empty (never clobbers user edits)."""
    if db.kb_count() == 0:
        for aid, title, body, tags in KB:
            db.add_kb_article(aid, title, body, tags)


def seed_demo_tickets(db: SmartDatabase) -> list[dict]:
    return [db.create_ticket(s, b, r) for s, b, r in DEMO_TICKETS]
