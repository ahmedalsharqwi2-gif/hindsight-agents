#!/usr/bin/env python3
"""Store the rule card in Meko as an artifact, read the same bytes back, and check the datapack boundary.

    export MEKO_API_KEY=... MEKO_DATAPACK_ID=...
    python3 -m tools.meko_artifact                 # storage checks only, no model calls
    python3 -m tools.meko_artifact --cases 5       # also run 5 held-out cases on the card from the artifact

What the run records in docs/results/meko-artifact.json, and what each line is evidence of:
  * the local card's SHA-256, the artifact's content_hash, and the hash of the bytes read back
    -> the bytes in Meko are the bytes in the repo (Meko addresses artifacts by content, so the
       hash is the pointer every run records)
  * the same hash asked of a second datapack comes back 404 ARTIFACT_NOT_FOUND
    -> artifacts belong to one datapack, which is the context separation this entry claims
  * with --cases, each case's fetch (hash, characters) is recorded, so a reader can check that
    the text the agents used came from the artifact and not from a local file
No accuracy claim is made from --cases: it is the same card text, sampled again.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hindsight import artifacts  # noqa: E402
from hindsight.meko import Meko  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = os.path.join(ROOT, "docs", "results", "pinned_card.txt")
OUT = os.path.join(ROOT, "docs", "results", "meko-artifact.json")
SECOND = os.environ.get("HINDSIGHT_DATAPACK_B")


def second_datapack(meko) -> str | None:
    """A datapack that is not the one this run uses, to show the artifact boundary."""
    if SECOND:
        return SECOND
    try:
        listing = meko.call("datapack_list", limit=100)
    except Exception as e:  # noqa: BLE001 - listing is a convenience, not the evidence
        print(f"could not list datapacks: {e}")
        return None
    items = (listing.get("data") or listing).get("items") if isinstance(listing, dict) else None
    for it in items or []:
        if it.get("datapack_id") and it.get("datapack_id") != meko.datapack_id:
            return it["datapack_id"]
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=0, help="held-out cases to run on the card from the artifact (costs model calls)")
    args = ap.parse_args()

    meko = Meko()
    meko.connect()
    described = meko.call("datapack_describe")
    record: dict = {
        "datapack": {"id": meko.datapack_id, "describe": described if isinstance(described, dict) else str(described)},
        "card_file": os.path.relpath(CARD, ROOT),
    }
    print(f"datapack {meko.datapack_id}")

    record["artifact"] = artifacts.roundtrip(meko, CARD, "pinned-rule-card.md")
    a = record["artifact"]
    print(f"stored {a['filename']} {a['size_bytes']} bytes as {a['content_hash'][:16]}… "
          f"identical={a['identical']} stored_in={a['stored_in']}")

    other = second_datapack(meko)
    if other:
        record["second_datapack"] = artifacts.missing_in(meko, a["content_hash"], other)
        s = record["second_datapack"]
        print(f"same hash in datapack {other[:8]}…: found={s['found']} status={s.get('status')}")
    else:
        record["second_datapack"] = {"skipped": "no second datapack available; set HINDSIGHT_DATAPACK_B"}
        print("no second datapack to check")

    if args.cases:
        from hindsight.artifacts import ArtifactCard
        from hindsight.experiment import summarize
        from hindsight.llm import LLM
        from hindsight.pipeline import Tracer, run_case
        from hindsight.scenario import make_cases

        held = make_cases(30, 11 + 1000)
        for c in held:
            c.id = "h" + c.id[4:]
        card = ArtifactCard(meko, a["content_hash"])
        tracer = Tracer(os.path.join(ROOT, "runs", "trace-artifact.jsonl"), mirror=False)
        rows = []
        for c in held[: args.cases]:
            card.start_case(c.id)
            r = run_case(c, LLM(), card, tracer, "meko-artifact-card")
            r.pop("_steps", None)
            r["card_fetch"] = card.fetches[-1] if card.fetches else {}
            rows.append(r)
            print(f"[artifact-card] {c.id} truth={r['truth']} final={r['final']} "
                  f"{'OK' if r['correct'] else 'MISS'} tok={r['total_tokens']} "
                  f"card_chars={r['card_fetch'].get('chars')}", flush=True)
        record["cases"] = {"condition": "meko-artifact-card", "rows": rows, "summary": summarize(rows)}

    with open(OUT, "w") as fh:
        json.dump(record, fh, indent=2, default=str)
    print(f"wrote {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
