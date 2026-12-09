"""Hash chain over the decision trace.

Every trace line carries `prev` (the previous line's `h`) and `h`, the SHA-256 of
`prev` plus the canonical JSON of the record itself. Editing a field, deleting a
line, reordering two lines or inserting one breaks the chain at that point, and
the verifier reports the line number and what it found.

What this proves, and what it does not:
* It proves the file is the file that was written, line for line, unless someone
  rebuilt the whole chain from edited content. Rebuilding is possible because the
  recorder is not a signing authority: there is no key and no external anchor.
* It does not prove the run happened. That would need a signature with a key the
  operator cannot mint, or the chain head published somewhere they do not control.
  We say this plainly rather than calling the trace "tamper proof".
"""
from __future__ import annotations

import hashlib
import json
import os

GENESIS = "0" * 64
CHAIN_FIELDS = ("prev", "h")


def canonical(obj: dict) -> str:
    """Stable bytes for hashing: sorted keys, no whitespace, no ASCII escaping."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def line_hash(prev: str, body: dict) -> str:
    return hashlib.sha256((prev + "\n" + canonical(body)).encode()).hexdigest()


def seal(record: dict, prev: str) -> dict:
    """Return the record with prev/h added. Any prev/h already present is replaced."""
    body = {k: v for k, v in record.items() if k not in CHAIN_FIELDS}
    h = line_hash(prev, body)
    return {**body, "prev": prev, "h": h}


def seal_lines(records: list[dict]) -> list[dict]:
    out, prev = [], GENESIS
    for r in records:
        r = seal(r, prev)
        out.append(r)
        prev = r["h"]
    return out


def verify(path: str) -> dict:
    """Walk a trace file and check the chain. Returns a report; never raises on a bad chain."""
    problems: list[str] = []
    lines = chained = 0
    prev = GENESIS
    first_bad = None
    head = None
    with open(path, "r", encoding="utf-8") as fh:
        for n, raw in enumerate(fh, 1):
            if not raw.strip():
                continue
            lines += 1
            try:
                rec = json.loads(raw)
            except json.JSONDecodeError as e:
                problems.append(f"line {n}: not valid JSON ({e.msg})")
                first_bad = first_bad or n
                continue
            if "h" not in rec or "prev" not in rec:
                problems.append(f"line {n}: no chain fields (written before the chain existed)")
                first_bad = first_bad or n
                continue
            chained += 1
            if rec["prev"] != prev:
                problems.append(f"line {n}: prev does not match the previous line's hash "
                                f"(a line was removed, inserted or reordered above it)")
                first_bad = first_bad or n
            body = {k: v for k, v in rec.items() if k not in CHAIN_FIELDS}
            if line_hash(rec["prev"], body) != rec["h"]:
                problems.append(f"line {n}: content does not match its own hash (this line was edited)")
                first_bad = first_bad or n
            prev = rec["h"]
            head = rec["h"]
    return {"path": path, "lines": lines, "chained": chained, "ok": not problems,
            "first_bad": first_bad, "head": head, "problems": problems}


def rechain(src: str, dst: str) -> dict:
    """Copy a trace through the chain (used once to seal traces written before it existed)."""
    records = []
    with open(src, "r", encoding="utf-8") as fh:
        for raw in fh:
            if raw.strip():
                records.append(json.loads(raw))
    sealed = seal_lines(records)
    tmp = dst + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in sealed:
            fh.write(json.dumps(r, default=str) + "\n")
    os.replace(tmp, dst)
    return {"records": len(sealed), "head": sealed[-1]["h"] if sealed else GENESIS}
