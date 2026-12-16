"""Print the audit report from SQL over the structured store.

    python3 -m tools.amp_audit --sqlite /tmp/audit.db
    python3 -m tools.amp_audit --sqlite /tmp/audit.db --query wrong_decisions
    python3 -m tools.amp_audit --print-sql

Every number here comes out of the database, not out of a Python walk over the JSON, so a judge
can check the report with a query of their own. The same queries run on the Meko AMP Postgres
database (`psql "$MEKO_AMP_DSN" -f tools/amp/audit.sql`).
"""
from __future__ import annotations

import argparse
import sqlite3
import textwrap

from hindsight import amp


def _print_table(rows, headers) -> None:
    if not rows:
        print("  (no rows)")
        return
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    print("  " + "  ".join(str(h).ljust(w) for h, w in zip(headers, widths)))
    print("  " + "  ".join("-" * w for w in widths))
    for r in rows:
        print("  " + "  ".join(str(v).ljust(w) for v, w in zip(r, widths)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sqlite")
    ap.add_argument("--query", default="all", choices=["all", *amp.QUERIES.keys()])
    ap.add_argument("--print-sql", action="store_true")
    a = ap.parse_args()

    if a.print_sql or not a.sqlite:
        for name, sql in amp.QUERIES.items():
            print(f"-- {name}\n{textwrap.dedent(sql).strip()};\n")
        if not a.sqlite:
            return

    con = sqlite3.connect(a.sqlite)
    names = list(amp.QUERIES) if a.query == "all" else [a.query]
    for name in names:
        cur = con.execute(amp.QUERIES[name])
        headers = [d[0] for d in cur.description]
        print(f"\n{name}")
        _print_table(cur.fetchall(), headers)
    con.close()


if __name__ == "__main__":
    main()
