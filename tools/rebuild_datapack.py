#!/usr/bin/env python3
"""Rebuild the Meko side of this entry from nothing, in one session.

    export MEKO_API_KEY=...          # key on the account that owns the datapacks
    python3 -m tools.rebuild_datapack

Why this exists: the datapack this entry was built on in December 2026 is no longer
reachable. Its two API keys return 401 and the account they belonged to has no datapacks,
so the Meko side is rebuilt from the repository itself:

  1. the two datapacks (the project one and the one that proves context separation)
  2. the 36 knowledge documents (16 policy, 20 distractors)
  3. the rule card, as a knowledge document and as an artifact
  4. a short training pass whose failures the agents turn into lessons, promoted to the datapack
  5. ten held-out decisions with the card and the lessons, recorded in a hash-chained trace
  6. the separation checks against the second datapack

Every step is recorded in runs/rebuild-state.json and skipped on a rerun, so a quota stop
costs nothing already done. What it produced goes into docs/results/rebuild.json, and the
README says plainly that this datapack was rebuilt on the date in that file.
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hindsight import artifacts  # noqa: E402
from hindsight.context import MekoContext  # noqa: E402
from hindsight.lessons import classify_failure, store_lesson, write_lesson  # noqa: E402
from hindsight.llm import LLM  # noqa: E402
from hindsight.meko import Meko  # noqa: E402
from hindsight.pinned import PinnedMeko  # noqa: E402
from hindsight.pipeline import Tracer, run_case  # noqa: E402
from hindsight.scenario import HANDBOOK, load_distractors, make_cases  # noqa: E402
from tools.meko_separation import TEAM_B_DOC, find_or_create, upload  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = os.path.join(ROOT, "docs", "results", "pinned_card.txt")
STATE = os.path.join(ROOT, "runs", "rebuild-state.json")
OUT = os.path.join(ROOT, "docs", "results", "rebuild.json")
TRACE = os.path.join(ROOT, "runs", "trace-rebuild.jsonl")
MAIN_NAME, SECOND_NAME = "hindsight", "hindsight-team-b"
CONDITION = "meko+pinned+lessons-v2"


def _conversation(meko, title: str) -> str | None:
    """Meko has answered conversation_create with the id at the top level and under `data`; accept both."""
    r = meko.call("conversation_create", title=title, agent_id="pipeline")
    for d in (r, (r or {}).get("data") if isinstance(r, dict) else None):
        if isinstance(d, dict):
            for k in ("conversation_id", "id"):
                if d.get(k):
                    return d[k]
    return None


def load_state() -> dict:
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"started": time.strftime("%Y-%m-%dT%H:%M:%S"), "docs": [], "lessons": [], "heldout": [], "card": {}}


def save(state: dict) -> None:
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w") as fh:
        json.dump(state, fh, indent=2, default=str)


def check_key(meko) -> dict:
    """One read against the live API: does this key work, and which datapacks can it see?"""
    listing = meko.rest("GET", "/datapacks?limit=100")
    items = (listing.get("data") or {}).get("items") if isinstance(listing.get("data"), dict) else listing.get("data")
    return {"datapacks": [{"id": d.get("datapack_id"), "name": d.get("datapack_name") or d.get("name")} for d in (items or [])]}


def main(argv=None) -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true", help="verify the key and list the datapacks, then stop")
    args = ap.parse_args(argv)

    state = load_state()
    llm = LLM()
    meko = Meko()
    meko.connect()

    if args.check_only:
        print(json.dumps(check_key(meko), indent=2, default=str))
        return

    if not state.get("datapack_id"):
        state["datapack_id"] = find_or_create(meko, MAIN_NAME, "Hindsight Agents: decision trace, lessons, rule card")
        state["team_b_id"] = find_or_create(meko, SECOND_NAME, "A conflicting synthetic context, to prove separation")
        save(state)
    meko.datapack_id = state["datapack_id"]
    print(f"datapacks: {state['datapack_id']} / {state['team_b_id']}")

    # 1-2. knowledge documents
    docs = {**HANDBOOK, **load_distractors()}
    done = set(state["docs"])
    for name, text in docs.items():
        if name in done:
            continue
        upload(meko, state["datapack_id"], name, text.encode())
        state["docs"].append(name)
        save(state)
    print(f"documents: {len(state['docs'])}/{len(docs)} in the datapack")

    # 3. the rule card: knowledge document and artifact
    card_text = open(CARD).read()
    if not state["card"].get("artifact_hash"):
        if "pinned-rule-card.md" not in state["docs"]:
            upload(meko, state["datapack_id"], "pinned-rule-card.md", card_text.encode())
            state["docs"].append("pinned-rule-card.md")
        state["card"] = artifacts.roundtrip(meko, CARD, "pinned-rule-card.md")
        save(state)
    print(f"card artifact: {state['card']['content_hash'][:16]}… identical={state['card']['identical']}")

    # 4. training pass -> lessons
    train = make_cases(6, 11)
    if len(state["lessons"]) < 3:
        conv_id = _conversation(meko, "rebuild training pass")
        ctx = MekoContext(meko, lessons=False, llm=llm)
        tracer = Tracer(os.path.join(ROOT, "runs", "trace-rebuild-train.jsonl"), mirror=False)
        for c in train:
            r = run_case(c, llm, ctx, tracer, "rebuild-train")
            if r["correct"]:
                continue
            for role, why in classify_failure(r, c):
                step = next(s for s in r["_steps"] if s["agent"] == role)
                lesson, _ = write_lesson(llm, role, c, step, why)
                stored = store_lesson(meko, role, lesson, c, conv_id, promote=True)
                if stored:
                    state["lessons"].append(stored)
                    save(state)
                    print(f"lesson ({role}) from {c.id}: {stored['text'][:70]}")
    print(f"lessons: {len(state['lessons'])} promoted")

    # 5. held-out decisions on the rebuilt datapack
    held = make_cases(30, 11 + 1000)
    for c in held:
        c.id = "h" + c.id[4:]
    want = held[: int(os.environ.get("REBUILD_CASES", "10"))]
    have = {r["case_id"] for r in state["heldout"]}
    if len(have) < len(want):
        ctx = PinnedMeko(meko, lessons=True, llm=llm, card=artifacts.fetch_text(meko, state["card"]["content_hash"]))
        tracer = Tracer(TRACE, mirror=os.environ.get("MIRROR", "1") == "1")
        for c in want:
            if c.id in have:
                continue
            r = run_case(c, llm, ctx, tracer, CONDITION)
            r.pop("_steps", None)
            state["heldout"].append(r)
            save(state)
            print(f"[{CONDITION}] {c.id} truth={r['truth']} final={r['final']} "
                  f"{'OK' if r['correct'] else 'MISS'} tok={r['total_tokens']}", flush=True)

    # 6. separation
    if not state.get("team_b_uploaded"):
        upload(meko, state["team_b_id"], "team-b-procurement-addendum.md", TEAM_B_DOC.encode())
        state["team_b_uploaded"] = True
        save(state)
    conv_id = _conversation(meko, "rebuild separation check")
    sep = {}
    for name, dp in ((MAIN_NAME, state["datapack_id"]), (SECOND_NAME, state["team_b_id"])):
        hits = meko.call("knowledgebase_search", query="purchase approval threshold team lead", datapack_id=dp,
                         conversation_id=conv_id, limit=8)
        docs_seen = sorted({(h.get("document_name") or h.get("filename") or "") for h in (hits.get("results") or [])})
        sep[name] = {"datapack_id": dp, "documents_returned": docs_seen}
        print(f"{name}: {docs_seen}")

    n = len(state["heldout"])
    summary = {
        "built": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "datapacks": {"main": state["datapack_id"], "second": state["team_b_id"]},
        "documents": len(state["docs"]),
        "card_artifact": state["card"],
        "lessons": len(state["lessons"]),
        "heldout": {"condition": CONDITION, "n": n,
                    "correct": sum(r["correct"] for r in state["heldout"]),
                    "mean_tokens": round(sum(r["total_tokens"] for r in state["heldout"]) / n, 1) if n else None},
        "separation": sep,
        "note": "This datapack was rebuilt from the repository on the date in 'built'; the December 2026 datapack "
                "the entry was first built on became unreachable (its API keys return 401).",
    }
    with open(OUT, "w") as fh:
        json.dump(summary, fh, indent=2, default=str)
    print(f"wrote {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
