#!/usr/bin/env python3
"""Run held-out cases with the rule card fetched from Meko instead of a local file.

    export MEKO_API_KEY=...
    HINDSIGHT_CASES=5 python3 -m tools.meko_card_run

Same held-out cases as the other conditions (`make_cases(30, 11 + 1000)`, ids h-001...).
Rows are appended to runs/state-MEKO.json under "meko-card-fetch", so the run resumes
if the free Gemini tier stops it. The Meko conversation mirror is off by default
(MIRROR=0): the free tier's 1,000 lifetime conversation_add_message calls are spent,
and this condition only needs the knowledge base reads.
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hindsight.experiment import summarize  # noqa: E402
from hindsight.llm import LLM  # noqa: E402
from hindsight.meko import Meko  # noqa: E402
from hindsight.meko_card import MekoCardFetch  # noqa: E402
from hindsight.pipeline import Tracer, run_case  # noqa: E402
from hindsight.scenario import make_cases  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get("HINDSIGHT_OUT", os.path.join(ROOT, "runs"))
CONDITION = "meko-card-fetch"


def main() -> None:
    state_path = os.path.join(OUT, "state-MEKO.json")
    state = json.load(open(state_path))
    rows = state["results"].setdefault(CONDITION, [])
    n_cases = int(os.environ.get("HINDSIGHT_CASES", "5"))

    held = make_cases(30, 11 + 1000)
    for c in held:
        c.id = "h" + c.id[4:]
    todo = [c for c in held if c.id not in {r["case_id"] for r in rows}][:n_cases]

    llm = LLM()
    meko = Meko()
    meko.connect()
    conv = meko.call("conversation_create", title="card fetched from Meko", agent_id="hindsight-card-fetch")
    conversation_id = conv.get("id") or conv.get("conversation_id")
    ctx = MekoCardFetch(meko, conversation_id)
    tracer = Tracer(os.path.join(OUT, "trace-MEKO.jsonl"), meko, mirror=os.environ.get("MIRROR", "0") == "1")

    deadline = time.time() + float(os.environ.get("HINDSIGHT_BUDGET_S", "600"))
    for c in todo:
        if time.time() > deadline:
            print("BUDGET REACHED, rerun to resume")
            break
        ctx.start_case(c.id)
        r = run_case(c, llm, ctx, tracer, CONDITION)
        r.pop("_steps", None)
        fetch = ctx.fetches[-1] if ctx.fetches else {}
        r["card_fetch"] = fetch
        rows.append(r)
        json.dump(state, open(state_path, "w"), indent=0)
        print(f"[{CONDITION}] {c.id} truth={r['truth']} final={r['final']} "
              f"{'OK' if r['correct'] else 'MISS'} tok={r['total_tokens']} card_chars={fetch.get('chars')}", flush=True)

    json.dump(ctx.fetches, open(os.path.join(ROOT, "docs", "results", "meko-card-fetch.json"), "w"), indent=2)
    print(json.dumps(summarize(rows)))


if __name__ == "__main__":
    main()
