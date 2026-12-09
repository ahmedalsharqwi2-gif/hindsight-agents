#!/usr/bin/env python3
"""Seal a trace with the hash chain, verify it, and show the chain catching edits.

    python3 -m tools.chain_trace verify --trace docs/results/trace-MEKO.jsonl
    python3 -m tools.chain_trace seal   --in runs/trace-MEKO.jsonl --out docs/results/trace-MEKO.jsonl
    python3 -m tools.chain_trace demo   --trace docs/results/trace-MEKO.jsonl --out docs/results/trace-chain.txt

`demo` copies the trace three times, breaks a different thing in each copy (an edited
field, a deleted line, two swapped lines) and runs the verifier on each, so the claim
"the check catches tampering" is shown rather than asserted. What the chain does and
does not prove is written down in hindsight/chain.py.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hindsight.chain import rechain, verify  # noqa: E402


def _copy(lines: list[str], path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)


def demo(trace: str, out: str) -> None:
    with open(trace, "r", encoding="utf-8") as fh:
        lines = [l for l in fh if l.strip()]
    report = [f"trace: {trace}", f"lines: {len(lines)}", ""]
    clean = verify(trace)
    report.append(f"1. as shipped: ok={clean['ok']}, {clean['lines']} lines, head {clean['head'][:16]}")
    report.append("")

    tmpdir = tempfile.mkdtemp(prefix="chain-demo-")

    # a. edit one field inside one line
    edited = list(lines)
    idx = min(10, len(edited) - 1)
    rec = json.loads(edited[idx])
    if rec.get("type") == "step" and isinstance(rec.get("prompt_digest"), str):
        rec["prompt_digest"] = rec["prompt_digest"][:40] + " [edited]"
    else:
        rec["tampered"] = True
    edited[idx] = json.dumps(rec) + "\n"
    p = os.path.join(tmpdir, "edited.jsonl")
    _copy(edited, p)
    r = verify(p)
    report.append(f"2. one field edited on line {idx+1}: ok={r['ok']}, first problem line {r['first_bad']}")
    report.extend(f"   {x}" for x in r["problems"][:3])
    report.append("")

    # b. delete a line
    deleted = [l for i, l in enumerate(lines) if i != idx]
    p = os.path.join(tmpdir, "deleted.jsonl")
    _copy(deleted, p)
    r = verify(p)
    report.append(f"3. line {idx+1} deleted: ok={r['ok']}, first problem line {r['first_bad']}")
    report.extend(f"   {x}" for x in r["problems"][:3])
    report.append("")

    # c. swap two neighbouring lines
    swapped = list(lines)
    if len(swapped) > idx + 1:
        swapped[idx], swapped[idx + 1] = swapped[idx + 1], swapped[idx]
    p = os.path.join(tmpdir, "swapped.jsonl")
    _copy(swapped, p)
    r = verify(p)
    report.append(f"4. lines {idx+1} and {idx+2} swapped: ok={r['ok']}, first problem line {r['first_bad']}")
    report.extend(f"   {x}" for x in r["problems"][:3])
    report.append("")

    # d. a forged line appended without a chain
    forged = list(lines)
    last = json.loads(forged[-1])
    fake = {k: v for k, v in last.items() if k not in ("prev", "h")}
    fake["run_id"] = fake.get("run_id", "forged") + "-forged"
    forged.append(json.dumps(fake) + "\n")
    p = os.path.join(tmpdir, "forged.jsonl")
    _copy(forged, p)
    r = verify(p)
    report.append(f"5. an unchained line appended: ok={r['ok']}, first problem line {r['first_bad']}")
    report.extend(f"   {x}" for x in r["problems"][:3])
    report.append("")
    report.append("What this proves: the file is the file that was written, line for line, unless someone")
    report.append("rebuilt the whole chain. It does not prove the run happened: that needs a signature with a")
    report.append("key the operator cannot mint, or the head published somewhere the operator does not control.")

    text = "\n".join(report)
    print(text)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["seal", "verify", "demo"])
    ap.add_argument("--trace")
    ap.add_argument("--in", dest="src")
    ap.add_argument("--out", dest="dst")
    a = ap.parse_args()
    if a.cmd == "seal":
        info = rechain(a.src, a.dst)
        print(json.dumps(info))
        r = verify(a.dst)
        print(f"verified: ok={r['ok']} lines={r['lines']} chained={r['chained']}")
        raise SystemExit(0 if r["ok"] else 1)
    if a.cmd == "verify":
        r = verify(a.trace)
        print(json.dumps({k: v for k, v in r.items() if k != "problems"}, indent=1))
        for p in r["problems"][:20]:
            print(" ", p)
        raise SystemExit(0 if r["ok"] else 1)
    demo(a.trace, a.dst)


if __name__ == "__main__":
    main()
