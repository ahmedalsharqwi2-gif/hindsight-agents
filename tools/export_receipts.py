"""Export decision receipts as a static site a judge can open with no install and no keys.

    python3 -m tools.export_receipts --trace docs/results/trace-MEKO.jsonl --out docs/receipts
    python3 -m tools.export_receipts --all          # every recorded run, not just the showcase set

Why static: the submission asks for a working demo, and a judge should not have to clone,
install Python and find a port to see one decision explained. `serve` is the live app; this is
the same pages written to disk, publishable on GitHub Pages, with the same hashes and the same
caveats. Both are generated from the same code path, so they cannot drift.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil

from hindsight import serve

# The showcase set: one decision the agents got right, one they got wrong (the malformed
# label, kept in the results on purpose), and one where an agent read a lesson written by an
# earlier agent. Picked by rule, not by hand, so a re-run picks the same kind of example.
SHOWCASE = [
    ("right", lambda rid, run: run["result"]["correct"] and run["run"]["condition"] == "pinned-only"),
    ("wrong", lambda rid, run: not run["result"]["correct"] and run["run"]["condition"] == "pinned-only"),
    ("lesson", lambda rid, run: any(
        str(c.get("text", "")).startswith("LESSON (") for s in (run.get("steps") or []) for c in (s.get("context") or [])
    )),
]


def pick(store, predicate, used):
    for rid, run in sorted(store.runs.items()):
        if rid in used or not run.get("result") or not run.get("run"):
            continue
        if predicate(rid, run):
            return rid
    return None


def static_page(title: str, body: str, sub: str, back_href: str) -> str:
    nav = (
        f"<header><a href='{back_href}'>Hindsight Agents</a>"
        "<span class='sub'>decision receipts, built only from the recorded trace</span></header>"
    )
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{serve.e(title)}</title><style>{serve.CSS}</style></head><body>{nav}"
        f"<main><h1>{serve.e(title)}</h1>{f'<p class=muted>{serve.e(sub)}</p>' if sub else ''}{body}</main></body></html>"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", default="docs/results/trace-MEKO.jsonl")
    ap.add_argument("--out", default="docs/receipts")
    ap.add_argument("--all", action="store_true", help="export every run, not just the showcase set")
    a = ap.parse_args()

    store = serve.Store(a.trace)
    out = a.out
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(os.path.join(out, "r"), exist_ok=True)

    chosen: list[tuple[str, str, str]] = []  # (label, run_id, one-line reason)
    if a.all:
        for rid, run in sorted(store.runs.items()):
            if run.get("result") and run.get("run"):
                chosen.append(("", rid, ""))
    else:
        used = set()
        for label, pred in SHOWCASE:
            rid = pick(store, pred, used)
            if rid:
                used.add(rid)
                run = store.runs[rid]
                reason = {
                    "right": "the agents got this one right: the receipt shows the rule that decided it",
                    "wrong": "the agents got this one wrong: the receipt shows exactly where the label broke",
                    "lesson": "an agent read a lesson an earlier agent wrote after a miss",
                }[label]
                chosen.append((label, rid, reason))

    cards = []
    for label, rid, reason in chosen:
        body = serve.receipt_body(store, rid, raw_inline=True)
        if body is None:
            continue
        html_doc = static_page(
            f"Receipt {rid}", body,
            f"condition {store.runs[rid]['run'].get('condition')} · case {store.runs[rid]['run'].get('case_id')}",
            "../index.html",
        )
        with open(os.path.join(out, "r", f"{rid}.html"), "w") as fh:
            fh.write(html_doc)
        r = store.receipt(rid)
        cards.append(
            "<div class=card>"
            f"<div class=big><a class=row href='r/{serve.e(rid)}.html'>{serve.e(rid)}</a></div>"
            f"<div class=kv><div>what this one shows</div><div>{serve.e(reason or '')}</div>"
            f"<div>request</div><div>{serve.e(serve.receipt._excerpt(r['request'], 150))}</div>"
            f"<div>decision</div><div>{serve.e(r['decision']['final'])} &middot; audit says "
            f"{serve.e(r['decision']['audit_says'])} &middot; "
            f"{'matches' if r['decision']['matches_audit'] else 'does not match'}</div>"
            f"<div>receipt hash</div><div><code>{serve.e(r['receipt_hash'][:32])}…</code></div></div></div>"
        )

    integ = store.integrity
    head = (
        "<div class=card><div class=big>Start here</div>"
        "<p class=muted>Three decisions from one recorded run of a three-agent purchase-approval "
        "system. Each page is built only from the recorded trace: no model call, no key, no server. "
        "Read one and you should be able to say what the agents decided, which rule they applied, and "
        "whether that was right.</p>"
        f"<div class=kv><div>trace file</div><div><code>{serve.e(store.path)}</code></div>"
        f"<div>hash chain</div><div>{'verified over ' + str(integ.get('lines_verified')) + ' lines' if integ.get('chain_ok') else 'NOT verified'}</div>"
        f"<div>head</div><div><code>{serve.e(str(integ.get('head'))[:32])}…</code></div>"
        f"<div>receipts exported</div><div>{len(cards)}</div></div>"
        "<p class=exc>A receipt proves this decision's evidence is the evidence recorded at the time, "
        "unless the whole chain was rebuilt. It does not prove the run happened: there is no signing "
        "key and the head sits in the same repository.</p></div>"
    )
    index = static_page("Hindsight Agents — decision receipts", head + "".join(cards),
                        "ContextCon entry, theme Show Your Work", "index.html")
    with open(os.path.join(out, "index.html"), "w") as fh:
        fh.write(index)

    manifest = {
        "trace": store.path,
        "runs_in_trace": len(store.runs),
        "exported": [rid for _, rid, _ in chosen],
        "chain": integ,
        "receipts": {rid: store.receipt(rid)["receipt_hash"] for _, rid, _ in chosen},
    }
    with open(os.path.join(out, "manifest.json"), "w") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
    print(f"wrote {len(chosen)} receipts + index.html to {out}")
    print(f"chain ok={integ.get('chain_ok')} lines={integ.get('lines_verified')}")


if __name__ == "__main__":
    main()
