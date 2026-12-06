"""Procurement approval scenario: handbook, rule engine (ground truth) and case generator.

The rule engine is deterministic code. It is the "audit outcome" the agents are
scored against. The agents never see it; they only see the handbook text (as
markdown documents) and, later, lessons that earlier agents wrote after a miss.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, asdict, field

FX = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27}
LABELS = ["AUTO_APPROVE", "MANAGER", "DEPT_HEAD", "CFO", "SECURITY_REVIEW", "REJECT"]

APPROVED_VENDORS = [
    "Notionly", "Slackwise", "Figmaform", "Linearly", "Datadawn", "Cloudnest", "Mailrelay",
    "Pixelpress", "Zoomly", "Gitforge", "Vaultkey", "Metricly", "Docusure", "Calendly-X",
    "Brightdesk", "Tablecraft", "Ledgerly", "Heliosync", "Orbitdb", "Paperclipr",
]
UNAPPROVED_VENDORS = [
    "Quickbyte", "Zapnova", "Moonlytics", "Fastgrid", "Cobaltly", "Pinpoint AI", "Hexaflow",
    "Dataloom", "Snapdesk", "Voltaic Apps",
]
HARDWARE_VENDORS = ["Dellmark", "Lenovate", "Keyboardia", "ScreenCo", "Printwell"]
OTHER_VENDORS = ["Atlas Air", "Skyroute", "Northwind Consulting", "Bluepeak Advisors", "OfficeBarn", "Paperhouse", "Brandlift"]

HANDBOOK = {
    "01-purpose-and-scope.md": """# Purchasing Policy: Purpose and Scope (POL-01)
This handbook applies to every purchase made with company money by any Northwind employee, contractor or intern.
It covers one-time purchases, subscriptions, travel and services. Each request is judged on its effective USD
amount (see POL-02) and its category (see POL-03 to POL-07). The outcome of a review is exactly one of:
AUTO_APPROVE, MANAGER, DEPT_HEAD, CFO, SECURITY_REVIEW or REJECT. The label names who must approve, or the
review step that must happen before anyone approves. Policy owners: Finance Operations. Last revision: October 2026.
""",
    "02-approval-thresholds.md": """# Approval Thresholds (POL-02)
Effective USD amount decides the approver, after the adjustments below and after any rule that rejects or
redirects the request (POL-03 to POL-07):
- Up to and including 250 USD: AUTO_APPROVE.
- Over 250 and up to and including 2,500 USD: MANAGER.
- Over 2,500 and up to and including 10,000 USD: DEPT_HEAD.
- Over 10,000 USD: CFO.
Effective USD amount = purchase amount converted to USD (POL-08), multiplied by 12 if the price is monthly
(annualised), plus the total already bought from the same vendor in the last 30 days (POL-09).
Thresholds are inclusive at the upper edge: exactly 250 USD is AUTO_APPROVE, exactly 2,500 is MANAGER.
""",
    "03-prohibited-purchases.md": """# Prohibited Purchases (POL-03)
The following are always REJECT, whatever the amount and whoever asks:
- Gift cards and prepaid cards of any kind, including "team rewards" and "customer thank-you" cards.
- Cryptocurrency or crypto-denominated payments.
- Personal items for the requester or their family.
Rejection is final at review time. The requester may open a new request with a different item.
""",
    "04-software-and-saas.md": """# Software and SaaS (POL-04)
Every software or SaaS purchase, of any amount, is checked against the Approved Vendor Registry (POL-10).
If the vendor is NOT on the registry, the label is SECURITY_REVIEW: Security must review the vendor before any
manager approves, and the amount thresholds do not apply at this stage. If the vendor IS on the registry, the
normal thresholds in POL-02 apply. Registry membership is checked by exact vendor name. "Free trial" requests
count as software purchases at their paid price.
""",
    "05-travel.md": """# Travel (POL-05)
Flights are economy class by default. Business class is allowed only when the single flight leg is longer than
6 hours. Business class on a leg of exactly 6 hours or less is REJECT. Where the class rule is met, normal
thresholds apply to the fare. Hotels and ground transport follow normal thresholds. Pre-approval is required
before booking; after-the-fact claims are handled as ordinary requests.
""",
    "06-conflict-of-interest.md": """# Conflict of Interest (POL-06)
A purchase from a vendor that is owned by, employs, or is run by the requester or a relative of the requester is
REJECT. The requester must disclose the relationship in the request. Undisclosed relationships found later are
handled by HR, not by this policy.
""",
    "07-emergency-it-purchases.md": """# Emergency IT Purchases (POL-07)
During an active IT outage declared by the IT on-call lead, hardware and software that restore service can be
bought without waiting for approval, up to and including 1,500 USD effective amount: AUTO_APPROVE. This applies
only to hardware and software, only while the outage is active, and only up to 1,500 USD. Above 1,500 USD the
ordinary rules apply, including the software vendor registry check. The conflict of interest and prohibited
purchase rules still apply during outages.
""",
    "08-currency-conversion.md": """# Currency Conversion (POL-08)
Finance converts all amounts to USD with these fixed quarterly rates: 1 EUR = 1.08 USD, 1 GBP = 1.27 USD,
1 USD = 1.00 USD. Other currencies need Finance to quote a rate before review. Apply the rate to the full
invoice amount, then use the USD result against the thresholds in POL-02. Round to whole dollars only at the
end of the calculation.
""",
    "09-repeat-purchases.md": """# Repeat Purchases and Split Orders (POL-09)
Splitting a purchase to stay under a threshold is not allowed. To prevent it, the effective amount includes
everything bought from the same vendor in the previous 30 days (by anyone in the requester's department),
added to the new purchase. Use the combined total against the thresholds. A new request does not need to
mention the earlier orders; the requester must state them when they are known.
""",
    "10-approved-vendor-registry.md": "# Approved Vendor Registry (POL-10)\nVendors approved by Security as of October 2026 (software and SaaS only):\n"
    + "\n".join(f"- {v}" for v in APPROVED_VENDORS)
    + "\nVendors not listed here have not been reviewed. Hardware, travel and service vendors are not tracked here.\n",
    "11-expense-reports.md": """# Expense Reports (POL-11)
Employees submit expense reports within 30 days of the spend. Receipts are required for every item above
25 USD. Meals while travelling are reimbursed up to 60 USD per day. Mileage is reimbursed at the published
company rate. Late reports need manager sign-off. This policy covers reimbursement, not purchase approval.
""",
    "12-office-supplies.md": """# Office Supplies (POL-12)
Routine supplies (paper, pens, toner, desk accessories) are ordered through the OfficeBarn account where
possible. They follow the normal thresholds in POL-02. Furniture is treated as hardware for approval purposes.
Recycling and disposal of old equipment is handled by Facilities.
""",
    "13-consulting-and-services.md": """# Consulting and Services (POL-13)
Consulting, advisory and agency services follow the normal thresholds in POL-02 on the full contract value.
A written statement of work is required above 2,500 USD. Services bought by retainer are priced by the monthly
fee times the number of months committed unless the fee is quoted monthly, in which case POL-02 annualises it.
""",
    "14-data-and-privacy.md": """# Data and Privacy (POL-14)
Any tool that stores customer personal data needs a data processing agreement signed by Legal. This is handled
inside the Security review for software. Employees must not paste customer data into unreviewed tools.
Security incidents are reported to security@northwind.example within one hour of discovery.
""",
    "15-travel-booking-process.md": """# Travel Booking Process (POL-15)
Use the corporate booking tool. Fares are refundable where the price difference is under 40 USD. Seat upgrades
and lounge access are personal expenses. Loyalty points belong to the employee. Trip changes within 24 hours of
departure need manager approval. This document describes the booking process; approval rules are in POL-05.
""",
    "16-vendor-onboarding.md": """# Vendor Onboarding (POL-16)
New vendors above 10,000 USD per year need a W-9 or equivalent, a signed MSA and a bank detail check by Finance.
Onboarding does not change the approval label of an individual purchase. Vendor onboarding takes about 10
business days. Do not start work with a vendor before onboarding completes.
""",
}


def load_distractors() -> dict:
    """Synthetic non-purchasing policy documents (see gen_distractors.py), disclosed in the README."""
    import glob, os
    d = os.path.join(os.path.dirname(__file__), "..", "docs", "distractors")
    return {os.path.basename(p): open(p).read() for p in sorted(glob.glob(os.path.join(d, "*.md")))}


@dataclass
class Fields:
    category: str  # software|hardware|travel_flight|office_supplies|consulting|gift_card|marketing
    vendor: str
    amount: float
    currency: str = "USD"
    billing: str = "one_time"  # one_time|monthly
    prior_30d_usd: float = 0.0
    flight_hours: float = 0.0
    flight_class: str = ""
    emergency_outage: bool = False
    related_party: bool = False


def effective_usd(f: Fields) -> float:
    base = f.amount * FX[f.currency]
    if f.billing == "monthly":
        base *= 12
    return round(base + f.prior_30d_usd, 2)


def decide(f: Fields) -> tuple[str, str, list[str]]:
    """Ground truth. Returns (label, reason, rule ids)."""
    eff = effective_usd(f)
    if f.category == "gift_card":
        return "REJECT", "Gift cards are prohibited (POL-03).", ["POL-03"]
    if f.related_party:
        return "REJECT", "Vendor is related to the requester (POL-06).", ["POL-06"]
    if f.category == "travel_flight" and f.flight_class == "business" and f.flight_hours <= 6:
        return "REJECT", f"Business class on a {f.flight_hours}h leg (6h or less) is not allowed (POL-05).", ["POL-05"]
    if f.emergency_outage and f.category in ("hardware", "software") and eff <= 1500:
        return "AUTO_APPROVE", f"Emergency IT purchase during an outage, effective {eff} USD <= 1,500 (POL-07).", ["POL-07"]
    if f.category == "software" and f.vendor not in APPROVED_VENDORS:
        return "SECURITY_REVIEW", f"Software vendor {f.vendor} is not on the approved registry (POL-04, POL-10).", ["POL-04", "POL-10"]
    rules = ["POL-02"]
    if f.currency != "USD":
        rules.append("POL-08")
    if f.billing == "monthly":
        rules.append("POL-02")
    if f.prior_30d_usd:
        rules.append("POL-09")
    if eff <= 250:
        label = "AUTO_APPROVE"
    elif eff <= 2500:
        label = "MANAGER"
    elif eff <= 10000:
        label = "DEPT_HEAD"
    else:
        label = "CFO"
    return label, f"Effective amount {eff} USD gives {label} (POL-02).", sorted(set(rules))


# ---------------------------------------------------------------- case generator

ITEMS = {
    "software": ["team licences", "an analytics subscription", "a design tool seat pack", "a monitoring plan", "an e-signature plan"],
    "hardware": ["laptops", "monitors", "docking stations", "a label printer", "keyboards"],
    "travel_flight": ["a flight to the partner summit", "a return flight for a client visit", "a flight to the sales offsite"],
    "office_supplies": ["printer toner and paper", "desk chairs", "whiteboards"],
    "consulting": ["a brand audit", "a security assessment", "market research"],
    "gift_card": ["gift cards for the support team", "prepaid cards as customer thank-you gifts"],
}
NAMES = ["Amira", "Jonas", "Priya", "Mateo", "Lena", "Kofi", "Hana", "Tariq", "Sofia", "Wei"]
DEPTS = ["Support", "Engineering", "Marketing", "Finance", "Sales", "Ops"]


@dataclass
class Case:
    id: str
    text: str
    truth_fields: dict
    truth_label: str
    truth_reason: str
    tags: list = field(default_factory=list)


def _money(v: float, cur: str, rng: random.Random, tags: list) -> str:
    sym = {"USD": "$", "EUR": "€", "GBP": "£"}[cur]
    if v >= 1000 and rng.random() < 0.35 and abs(v / 1000 - round(v / 1000, 1)) < 1e-9:
        tags.append("k-notation")
        return f"{sym}{v/1000:g}k"
    return f"{sym}{v:,.0f}"


def make_case(i: int, rng: random.Random, force: dict | None = None) -> Case:
    force = force or {}
    tags: list[str] = []
    cat = force.get("category") or rng.choices(
        ["software", "hardware", "travel_flight", "office_supplies", "consulting", "gift_card"],
        weights=[34, 20, 14, 8, 12, 5])[0]
    cur = force.get("currency") or rng.choices(["USD", "EUR", "GBP"], weights=[55, 30, 15])[0]
    billing = "one_time"
    if cat == "software":
        billing = force.get("billing") or rng.choice(["one_time", "monthly", "monthly"])
        vendor = force.get("vendor") or rng.choice(APPROVED_VENDORS + UNAPPROVED_VENDORS * 2)
    elif cat == "hardware":
        vendor = rng.choice(HARDWARE_VENDORS)
    elif cat == "travel_flight":
        vendor = rng.choice(["Atlas Air", "Skyroute"])
    elif cat == "office_supplies":
        vendor = rng.choice(["OfficeBarn", "Paperhouse"])
    elif cat == "consulting":
        vendor = rng.choice(["Northwind Consulting", "Bluepeak Advisors", "Brandlift"])
    else:
        vendor = rng.choice(["GiftHub", "CardCorner"])
    # amounts: aim near thresholds on purpose
    anchors = [180, 240, 250, 400, 900, 1800, 2400, 2500, 3200, 5000, 8800, 9900, 12000]
    amount = float(force.get("amount") or rng.choice(anchors))
    if billing == "monthly":
        amount = float(force.get("amount") or rng.choice([15, 20, 49, 99, 180, 220, 450, 900]))
    amount = float(round(amount * (0.9 if cur != "USD" and rng.random() < 0.5 else 1.0)))
    prior = 0.0
    if rng.random() < force.get("prior_p", 0.25) and cat not in ("gift_card",):
        prior = float(rng.choice([150, 400, 900, 1200, 2000]))
        tags.append("prior-orders")
    hours = 0.0
    cls = ""
    if cat == "travel_flight":
        hours = float(rng.choice([2.5, 4, 6, 6, 7.5, 9, 11]))
        cls = rng.choice(["economy", "business", "business"])
        if cls == "business" and hours == 6:
            tags.append("edge-6h")
    emergency = cat in ("hardware", "software") and rng.random() < 0.18
    related = rng.random() < 0.06
    if emergency:
        tags.append("outage")
    if related:
        tags.append("related-party")
    if cur != "USD":
        tags.append("fx")
    if billing == "monthly":
        tags.append("monthly")
    if cat == "software" and vendor in UNAPPROVED_VENDORS:
        tags.append("unapproved-vendor")
    f = Fields(cat, vendor, amount, cur, billing, prior, hours, cls, emergency, related)
    label, reason, _ = decide(f)

    who, dept = rng.choice(NAMES), rng.choice(DEPTS)
    item = rng.choice(ITEMS[cat])
    price = _money(amount, cur, rng, tags)
    per = " per month" if billing == "monthly" else ""
    if cat == "travel_flight":
        item += f" ({hours:g} hour flight, {cls} class)"
    parts = [f"Hi, {who} from {dept} here. I'd like to buy {item} from {vendor} for {price}{per}."]
    if prior:
        parts.append(f"For context, our department already ordered about ${prior:,.0f} from {vendor} two weeks ago.")
    if emergency:
        parts.append("This is urgent: the production outage declared by the IT on-call lead is still active and this restores service.")
    if related:
        parts.append(f"Disclosure: {vendor} is run by my brother-in-law.")
    parts.append(rng.choice(["Please approve.", "Thanks!", "Let me know what you need from me.", "Need it this week."]))
    return Case(f"case-{i:03d}", " ".join(parts), asdict(f), label, reason, tags)


def make_cases(n: int, seed: int) -> list[Case]:
    rng = random.Random(seed)
    return [make_case(i, rng) for i in range(1, n + 1)]


if __name__ == "__main__":
    import collections
    cs = make_cases(60, 7)
    print(collections.Counter(c.truth_label for c in cs))
    toks = sum(len(t.split()) for t in HANDBOOK.values())
    print("handbook words", toks)
    print(json.dumps(asdict(cs[0]), indent=1))
