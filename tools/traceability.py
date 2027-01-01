#!/usr/bin/env python3
"""Measure what the trace can answer, instead of claiming an accuracy gain.

    python3 -m tools.traceability --trace docs/results/trace-MEKO.jsonl

Accuracy is not where this build wins: at n=30 the card alone and the card plus Meko retrieval
both score 28/30 (see docs/RESULTS.md). So this measures three things the entry actually claims,
all computable from the recorded trace with no model calls:

  cited_rules_traceable   share of decisions where every rule the agents cited was present in the
                          context retrieved for that decision. A citation with no retrieved source
                          is exactly what an auditor cannot follow, and `blackbox check` reports it
                          as a problem for the two runs that have it.
  steps_to_explain        steps a reader has to walk to explain one decision (the trace's own length).
  explain_chars           characters in the plain-language `why` account of one decision, the
                          thing a judge reads in the two minutes the challenge asks about.

Nothing here is a user study: explain_chars is a length, not a reading time.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hindsight import blackbox  # noqa: E402

RULE = re.compile(r"POL-\d\d")


def rule_ids(texts) -> set[str]:
    out: set[str] = set()
    for t in texts:
        out.update(RULE.findall(str(t)))
    return out


def measure(run: dict) -> dict:
    steps = run["steps"]
    cited = rule_ids([s["output"].get("applicable_rules") or [] for s in steps])
    retrieved = rule_ids([c.get("text", "") for s in steps for c in (s.get("context") or [])])
    return {
        "cited": sorted(cited),
        "retrieved": sorted(retrieved),
        "missing": sorted(cited - retrieved),
        "traceable": not (cited - retrieved),
        "steps": len(steps),
        "explain_chars": len(blackbox.explain(run)),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", default="docs/results/trace-MEKO.jsonl")
    ap.add_argument("--out", default="docs/results/traceability.md")
    args = ap.parse_args()

    runs = {k: v for k, v in blackbox.load(args.trace).items() if v["result"]}
    by_condition: dict[str, list[dict]] = {}
    for rid, run in runs.items():
        by_condition.setdefault(run["run"]["condition"], []).append(measure(run))

    lines = ["| Condition | Decisions | Cited rules all traceable | Median steps | Median characters to explain one decision |",
             "|---|---|---|---|---|"]
    rows_out = {}
    for cond in sorted(by_condition):
        ms = by_condition[cond]
        ok = sum(1 for m in ms if m["traceable"])
        steps = statistics.median(m["steps"] for m in ms)
        chars = statistics.median(m["explain_chars"] for m in ms)
        rows_out[cond] = {"decisions": len(ms), "traceable": ok, "median_steps": steps, "median_explain_chars": chars}
        lines.append(f"| `{cond}` | {len(ms)} | {ok}/{len(ms)} | {steps:g} | {chars:,.0f} |")

    total = sum(len(v) for v in by_condition.values())
    missing = [m for ms in by_condition.values() for m in ms if not m["traceable"]]
    text = "\n".join(lines) + (
        f"\n\n{total} decisions in this trace; {total - len(missing)} of them cite only rules that were retrieved "
        f"for that decision. The {len(missing)} that do not are the two runs `blackbox check` already names "
        f"(POL-01 cited, never retrieved), kept in the table rather than hidden.\n\n"
        "Read `full-context` separately: it puts the whole handbook in the prompt, so every citation is traceable "
        "by construction and the row says nothing about retrieval. The rows that mean something are the ones that "
        "retrieve: there a citation is traceable only if the retrieval actually returned that rule.\n"
    )
    print(text)
    with open(args.out, "w") as fh:
        fh.write(text)
    with open(os.path.splitext(args.out)[0] + ".json", "w") as fh:
        json.dump(rows_out, fh, indent=2)


if __name__ == "__main__":
    main()
