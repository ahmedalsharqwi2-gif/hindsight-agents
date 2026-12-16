"""A decision receipt: one decision, its evidence, its hash.

The receipt is built only from a recorded trace. It needs no API key, makes no
model call, and is deterministic: the same trace always produces the same bytes
and therefore the same receipt hash.

It exists because the judging question for this challenge is not "does the system
work" but "can someone who has never seen it explain one decision in two minutes".
A receipt is the smallest artefact that answers that: what was asked, what each
agent looked up, which rules it cited, what it decided, whether that was right,
and what it cost.

What a receipt proves, and what it does not:
* It proves this decision's evidence is the evidence recorded at the time, unless
  the whole hash chain was rebuilt. The receipt hash covers the receipt body, not
  the trace; the trace's own chain (hindsight/chain.py) is verified separately and
  its result is copied into the receipt as a claim, with the line count it covered.
* It does not prove the run happened. No signing key, no external anchor.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from .chain import canonical

SCHEMA = "hindsight.receipt/1"

# The fields of a step output worth showing a reader, per agent. Anything else is
# still in the trace; the receipt shows the decision-relevant part.
SHOWN_OUTPUT = {
    "intake": ("category", "vendor", "amount", "currency", "billing", "prior_30d_usd"),
    "policy": ("applicable_rules", "effective_usd", "proposed_label"),
    "approver": ("decision", "rationale"),
}

EXCERPT_CHARS = 240


def _excerpt(text: str, n: int = EXCERPT_CHARS) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _step(step: dict) -> dict:
    agent = step.get("agent", "")
    out = step.get("output") or {}
    kept = {k: out.get(k) for k in SHOWN_OUTPUT.get(agent, ()) if k in out}
    retrieved = []
    for item in step.get("context") or []:
        retrieved.append(
            {
                "source": item.get("source"),
                "id": item.get("id"),
                "score": item.get("score"),
                "excerpt": _excerpt(item.get("text")),
            }
        )
    usage = step.get("usage") or {}
    return {
        "n": int(step.get("step", 0)) + 1,
        "agent": agent,
        "asked": _excerpt(step.get("query"), 300),
        "retrieved": retrieved,
        "retrieved_count": len(retrieved),
        "outcome": kept,
        "tokens": {
            "input": usage.get("input_tokens"),
            "output": usage.get("output_tokens"),
            "total": usage.get("total_tokens"),
            "model": usage.get("model"),
        },
    }


def build(run_id: str, run: dict, integrity: dict | None = None) -> dict:
    """Build the receipt body for one loaded run (see hindsight.blackbox.load)."""
    record = run.get("run") or {}
    result = run.get("result") or {}
    steps = [_step(s) for s in (run.get("steps") or [])]
    cited = sorted({r for s in steps for r in (s["outcome"].get("applicable_rules") or [])})
    t = record.get("t")
    recorded_at = (
        datetime.fromtimestamp(t, tz=timezone.utc).isoformat().replace("+00:00", "Z") if t else None
    )
    body = {
        "schema": SCHEMA,
        "run_id": run_id,
        "case_id": record.get("case_id"),
        "condition": record.get("condition"),
        "recorded_at": recorded_at,
        "request": record.get("text"),
        "steps": steps,
        "decision": {
            "final": result.get("final"),
            "audit_says": result.get("truth"),
            "matches_audit": result.get("correct"),
            "rationale": _excerpt(result.get("rationale"), 400),
        },
        "rules_cited": cited,
        "cost": {"total_tokens": result.get("total_tokens"), "llm_calls": result.get("llm_calls")},
        "integrity": integrity or {},
    }
    body["receipt_hash"] = receipt_hash(body)
    return body


def receipt_hash(body: dict) -> str:
    """SHA-256 over the canonical receipt body, excluding the hash field itself."""
    payload = {k: v for k, v in body.items() if k != "receipt_hash"}
    return hashlib.sha256(canonical(payload).encode()).hexdigest()


def verify(body: dict) -> bool:
    return body.get("receipt_hash") == receipt_hash(body)


def to_text(body: dict) -> str:
    """Plain-language account, same facts as the HTML page, for the CLI and for diffs."""
    lines = [
        f"Decision receipt {body['run_id']}  ({body.get('condition')}, case {body.get('case_id')})",
        f"Request: {body.get('request')}",
        "",
    ]
    for s in body["steps"]:
        lines.append(f"{s['n']}. {s['agent']}: asked \"{s['asked']}\"")
        if s["retrieved"]:
            by = {}
            for it in s["retrieved"]:
                by[it["source"]] = by.get(it["source"], 0) + 1
            lines.append("   retrieved: " + ", ".join(f"{v} {k}" for k, v in sorted(by.items())))
        else:
            lines.append("   retrieved: nothing")
        for k, v in s["outcome"].items():
            lines.append(f"   {k}: {v}")
        lines.append(f"   cost: {s['tokens']['input']} in / {s['tokens']['output']} out")
    d = body["decision"]
    lines += [
        "",
        f"Decision: {d['final']}",
        f"Audit says: {d['audit_says']} ({'matches' if d['matches_audit'] else 'does NOT match'})",
        f"Cost: {body['cost']['total_tokens']} tokens over {body['cost']['llm_calls']} model calls",
    ]
    integ = body.get("integrity") or {}
    if integ:
        lines.append(
            f"Trace integrity: {integ.get('lines_verified')} lines verified, chain ok={integ.get('chain_ok')}, "
            f"head {str(integ.get('head'))[:16]}"
        )
    lines.append(f"Receipt hash: {body['receipt_hash']}")
    return "\n".join(lines)


def dumps(body: dict) -> str:
    return json.dumps(body, indent=2, ensure_ascii=False, sort_keys=True)
