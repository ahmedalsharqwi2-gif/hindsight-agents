"""The decision trace as rows in a database, and the audit report as a query.

Two stores, one schema (`tools/amp/schema.sql`):
* Meko AMP — the Postgres database that lives inside the datapack, which the ContextCon judging
  criteria name explicitly ("Blending the use of data infrastructure, Postgres inside the
  context"). Loading there is `tools/amp_load.py --apply --dsn ...`.
* SQLite — used by the tests and by anyone who wants to check the queries without a server.
  Same DDL, same SQL, same numbers.

The trace stays the record of record: this is a projection of it. If the two ever disagree, the
trace wins and the loader is wrong. `tools/amp_load.py --check` compares row counts against the
trace for exactly that reason.
"""
from __future__ import annotations

import os

from . import blackbox, receipt

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "tools", "amp", "schema.sql")

TABLES = ("decisions", "steps", "retrievals", "rules_cited")


def sql_literal(value) -> str:
    """A SQL literal, quoted the only way that is safe for both targets."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int,)):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def rows_from_trace(trace_path: str, chain: dict | None = None) -> dict[str, list[dict]]:
    runs = blackbox.load(trace_path)
    out: dict[str, list[dict]] = {t: [] for t in TABLES}
    for run_id, run in runs.items():
        if not run.get("run") or not run.get("result"):
            continue
        r = receipt.build(run_id, run, chain or {})
        d = r["decision"]
        out["decisions"].append({
            "run_id": r["run_id"],
            "case_id": r.get("case_id"),
            "condition": r.get("condition"),
            "request": r.get("request"),
            "final": d.get("final"),
            "audit_says": d.get("audit_says"),
            "matches_audit": bool(d.get("matches_audit")),
            "total_tokens": r["cost"].get("total_tokens"),
            "llm_calls": r["cost"].get("llm_calls"),
            "receipt_hash": r["receipt_hash"],
            "recorded_at": r.get("recorded_at"),
        })
        for s in r["steps"]:
            out["steps"].append({
                "run_id": run_id, "step_no": s["n"], "agent": s["agent"], "query": s["asked"],
                "tokens_in": s["tokens"].get("input"), "tokens_out": s["tokens"].get("output"),
                "model": s["tokens"].get("model"),
            })
            for i, item in enumerate(s["retrieved"], start=1):
                out["retrievals"].append({
                    "run_id": run_id, "step_no": s["n"], "ordinal": i, "source": item.get("source"),
                    "item_id": item.get("id"),
                    "score": float(item["score"]) if isinstance(item.get("score"), (int, float)) else None,
                    "excerpt": item.get("excerpt"),
                })
        for rule in r["rules_cited"]:
            out["rules_cited"].append({"run_id": run_id, "rule_id": rule})
    return out


def insert_sql(rows: dict[str, list[dict]]) -> str:
    lines = ["BEGIN;"]
    for table in TABLES:
        for row in rows[table]:
            cols = ", ".join(row.keys())
            vals = ", ".join(sql_literal(v) for v in row.values())
            lines.append(f"INSERT INTO {table} ({cols}) VALUES ({vals});")
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n"


def schema_sql() -> str:
    with open(SCHEMA_PATH) as fh:
        return fh.read()


# The audit report, as SQL. Each query answers a question a judge or an auditor would ask.
QUERIES = {
    "headline_by_condition": """
        SELECT condition,
               COUNT(*) AS decisions,
               SUM(matches_audit) AS right,
               ROUND(100.0 * SUM(matches_audit) / COUNT(*), 1) AS pct_right,
               ROUND(AVG(total_tokens), 0) AS mean_tokens,
               MIN(total_tokens) AS min_tokens,
               MAX(total_tokens) AS max_tokens
        FROM decisions
        GROUP BY condition
        ORDER BY condition
    """,
    "wrong_decisions": """
        SELECT d.run_id, d.case_id, d.condition, d.final, d.audit_says
        FROM decisions d
        WHERE d.matches_audit = 0
        ORDER BY d.condition, d.case_id
    """,
    "rules_that_decide": """
        SELECT r.rule_id, COUNT(*) AS decisions_citing
        FROM rules_cited r
        GROUP BY r.rule_id
        ORDER BY decisions_citing DESC, r.rule_id
    """,
    "cost_by_agent": """
        SELECT s.agent, COUNT(*) AS steps, ROUND(AVG(s.tokens_in + s.tokens_out), 0) AS mean_tokens
        FROM steps s
        GROUP BY s.agent
        ORDER BY mean_tokens DESC
    """,
    "retrieval_mix": """
        SELECT r.source, COUNT(*) AS items, COUNT(DISTINCT r.run_id) AS runs
        FROM retrievals r
        GROUP BY r.source
        ORDER BY items DESC
    """,
    "one_decision": """
        SELECT d.run_id, d.request, d.final, d.audit_says, d.matches_audit, d.total_tokens,
               d.receipt_hash, s.step_no, s.agent, s.query, s.tokens_in, s.tokens_out
        FROM decisions d
        JOIN steps s ON s.run_id = d.run_id
        WHERE d.run_id = :run_id
        ORDER BY s.step_no
    """,
}
