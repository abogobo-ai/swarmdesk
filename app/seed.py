"""Seed data — knowledge base articles and demo tickets.

Kept deliberately small and realistic: this is the workspace a judge
sees on first load. Run automatically on first server start when the
database is empty.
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
     "billing invoice pdf"),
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
]


def seed(db: SmartDatabase) -> None:
    for aid, title, body, tags in KB:
        db.add_kb_article(aid, title, body, tags)


def seed_demo_tickets(db: SmartDatabase) -> list[dict]:
    return [db.create_ticket(s, b, r) for s, b, r in DEMO_TICKETS]
