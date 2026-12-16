"""Load the trace into the structured audit store, and print the audit report from SQL.

    python3 -m tools.amp_load --sqlite /tmp/audit.db          # local, no server, for tests
    python3 -m tools.amp_load --sql out.sql                   # statements to run anywhere
    python3 -m tools.amp_load --apply --dsn "$MEKO_AMP_DSN"   # Meko AMP (Postgres)
    python3 -m tools.amp_load --check --sqlite /tmp/audit.db  # row counts must match the trace

    python3 -m tools.amp_audit --sqlite /tmp/audit.db         # the report, from queries only
    python3 -m tools.amp_audit --print-sql                    # the queries themselves

Why a database at all: the challenge's Meko criterion names Postgres explicitly, and an audit
trail that can only be read by re-running Python is not an audit trail. These tables are a
projection of the trace, never a second source of truth: `--check` fails if the counts disagree.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys

from hindsight import amp, chain


def _sqlite_load(db_path: str, rows: dict) -> None:
    if os.path.exists(db_path):
        os.remove(db_path)
    con = sqlite3.connect(db_path)
    try:
        con.executescript(amp.schema_sql())
        for table in amp.TABLES:
            for row in rows[table]:
                cols = ", ".join(row.keys())
                marks = ", ".join("?" for _ in row)
                con.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(row.values()))
        con.commit()
    finally:
        con.close()


def _pg_load(dsn: str, rows: dict) -> None:
    try:
        import psycopg2  # optional: only needed for --apply
    except ImportError:
        raise SystemExit("--apply needs psycopg2 (pip install psycopg2-binary) or use --sql")
    con = psycopg2.connect(dsn)
    try:
        with con.cursor() as cur:
            cur.execute(amp.schema_sql())
            for table in amp.TABLES:
                cur.execute(f"DELETE FROM {table}")
                for row in rows[table]:
                    cols = ", ".join(row.keys())
                    marks = ", ".join(["%s"] * len(row))
                    cur.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(row.values()))
        con.commit()
    finally:
        con.close()


def _check(db_path: str, rows: dict) -> int:
    con = sqlite3.connect(db_path)
    bad = 0
    try:
        for table in amp.TABLES:
            n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            want = len(rows[table])
            flag = "ok" if n == want else "MISMATCH"
            print(f"{table:12} db={n:<6} trace={want:<6} {flag}")
            bad += 0 if n == want else 1
        # The projection must agree with the trace on the thing that matters: the verdicts.
        db_right = con.execute("SELECT COALESCE(SUM(matches_audit),0) FROM decisions").fetchone()[0]
        trace_right = sum(1 for d in rows["decisions"] if d["matches_audit"])
        print(f"{'verdicts':12} db={db_right:<6} trace={trace_right:<6} {'ok' if db_right == trace_right else 'MISMATCH'}")
        bad += 0 if db_right == trace_right else 1
    finally:
        con.close()
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trace", default="docs/results/trace-MEKO.jsonl")
    ap.add_argument("--sqlite", help="write a local SQLite database")
    ap.add_argument("--sql", help="write the INSERT statements to this file")
    ap.add_argument("--apply", action="store_true", help="load into Postgres at --dsn")
    ap.add_argument("--dsn", default=os.environ.get("MEKO_AMP_DSN"))
    ap.add_argument("--check", action="store_true", help="compare row counts against the trace (needs --sqlite)")
    a = ap.parse_args()

    chain_info = {}
    try:
        v = chain.verify(a.trace)
        chain_info = {"chain_ok": v.get("ok"), "lines_verified": v.get("lines"), "head": v.get("head")}
    except Exception as exc:
        chain_info = {"chain_ok": False, "error": str(exc)}
    rows = amp.rows_from_trace(a.trace, chain_info)
    print(f"{len(rows['decisions'])} decisions, {len(rows['steps'])} steps, "
          f"{len(rows['retrievals'])} retrievals, {len(rows['rules_cited'])} rule citations")

    if a.sql:
        with open(a.sql, "w") as fh:
            fh.write(amp.schema_sql())
            fh.write("\n")
            fh.write(amp.insert_sql(rows))
        print(f"wrote {a.sql}")
    if a.sqlite:
        _sqlite_load(a.sqlite, rows)
        print(f"wrote {a.sqlite}")
    if a.apply:
        if not a.dsn:
            raise SystemExit("--apply needs --dsn or MEKO_AMP_DSN")
        _pg_load(a.dsn, rows)
        print("loaded into Postgres")
    if a.check:
        if not a.sqlite:
            raise SystemExit("--check needs --sqlite")
        sys.exit(1 if _check(a.sqlite, rows) else 0)
    if not (a.sql or a.sqlite or a.apply or a.check):
        ap.print_help()


if __name__ == "__main__":
    main()
