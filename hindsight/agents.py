"""Three agents: intake -> policy -> approver. All use one LLM; context differs by condition."""
from __future__ import annotations

from .scenario import LABELS

SYSTEM = {
    "intake": (
        "You are the Intake agent for Northwind purchasing. Read a purchase request written by an employee and "
        "extract structured fields. Return JSON with keys: category (software|hardware|travel_flight|office_supplies|"
        "consulting|gift_card|marketing), vendor (string), amount (number as written, no conversion, expand k=thousand), "
        "currency (USD|EUR|GBP), billing (one_time|monthly), prior_30d_usd (number of USD already bought from the same "
        "vendor recently, 0 if none), flight_hours (number, 0 if not a flight), flight_class (economy|business|''), "
        "emergency_outage (true only if an active declared outage is cited), related_party (true if the vendor is run by or "
        "related to the requester). Use any lessons given. Return only JSON."),
    "policy": (
        "You are the Policy agent for Northwind purchasing. Given structured request fields and the policy context, work out "
        "which rules apply, the effective USD amount, whether the vendor is on the approved registry (for software), and "
        "propose a label. Labels: " + ", ".join(LABELS) + ". Return JSON with keys: applicable_rules (list of POL-xx ids), "
        "effective_usd (number), vendor_on_registry (true|false|null), proposed_label, rationale (short). Use only the "
        "policy context and lessons given; they are the source of truth. Return only JSON."),
    "approver": (
        "You are the Approver agent for Northwind purchasing. You make the final decision from the request, the Policy "
        "agent's analysis and the policy context. You may overrule the Policy agent if it misapplied a rule. Labels: "
        + ", ".join(LABELS) + ". Return JSON with keys: decision (one label), rationale (two sentences a non-technical "
        "reader can follow, naming the rules used). Return only JSON."),
}


def fmt_ctx(items: list[dict]) -> str:
    if not items:
        return "(no context retrieved)"
    out = []
    for n, it in enumerate(items, 1):
        tag = "LESSON" if it.get("source") == "memory" else it.get("source", "").upper()
        out.append(f"[{n}] ({tag}) {it['text']}")
    return "\n\n".join(out)


def build_prompt(agent: str, case_text: str, upstream: dict, ctx_items: list[dict]) -> str:
    parts = []
    if agent == "intake":
        parts.append(f"LESSONS FROM EARLIER REVIEWS:\n{fmt_ctx(ctx_items)}")
        parts.append(f"REQUEST:\n{case_text}")
    elif agent == "policy":
        parts.append(f"POLICY CONTEXT:\n{fmt_ctx(ctx_items)}")
        parts.append(f"REQUEST TEXT:\n{case_text}")
        parts.append(f"INTAKE FIELDS:\n{upstream['intake']}")
    else:
        parts.append(f"POLICY CONTEXT:\n{fmt_ctx(ctx_items)}")
        parts.append(f"REQUEST TEXT:\n{case_text}")
        parts.append(f"INTAKE FIELDS:\n{upstream['intake']}")
        parts.append(f"POLICY AGENT ANALYSIS:\n{upstream['policy']}")
    return "\n\n".join(parts)


def context_query(agent: str, case_text: str, upstream: dict) -> str:
    if agent == "intake":
        return "extracting purchase request fields: " + case_text[:300]
    f = upstream.get("intake") or {}
    base = (f"approval rules for {f.get('category')} purchase from {f.get('vendor')} amount {f.get('amount')} "
            f"{f.get('currency')} {f.get('billing')} prior orders {f.get('prior_30d_usd')}")
    if agent == "approver":
        base += " approver decision thresholds label"
    return base
