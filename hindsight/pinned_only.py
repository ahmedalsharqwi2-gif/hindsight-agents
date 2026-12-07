"""Ablation requested by a reviewer: the pinned rule card ALONE, no Meko retrieval, no planner call.

Runs the same 30 held-out cases as the other conditions and appends the rows to runs/state-MEKO.json under the key
"pinned-only". The run is still recorded as a Meko conversation (flight recorder), but Meko is not used for retrieval.
Resumable: rerun to continue after a quota stop.
"""
import json, os, time
from .llm import LLM
from .pipeline import Tracer, run_case
from .scenario import make_cases
from .experiment import summarize

OUT = os.environ.get("HINDSIGHT_OUT", "runs")


class PinnedOnly:
    name = "pinned-only"

    def __init__(self, card):
        self.card = card

    def get(self, query, agent, conv_id=None):
        if agent == "intake":
            return []
        return [{"source": "pinned", "id": "card", "score": None, "text": self.card}]


def main():
    state_path = f"{OUT}/state-MEKO.json"
    state = json.load(open(state_path))
    rows = state["results"].setdefault("pinned-only", [])
    card = open(f"{OUT}/pinned_card.txt").read()
    held = make_cases(30, 11 + 1000)
    for c in held:
        c.id = "h" + c.id[4:]
    llm = LLM()
    from .meko import Meko
    mirror = os.environ.get("MIRROR", "1") == "1"
    meko = None
    if mirror:  # with MIRROR=0 the ablation is fully offline except for the Gemini calls: no Meko connection at all
        meko = Meko(); meko.connect()
    tracer = Tracer(f"{OUT}/trace-MEKO.jsonl", meko, mirror=mirror)
    deadline = time.time() + float(os.environ.get("HINDSIGHT_BUDGET_S", "100"))
    done = {r["case_id"] for r in rows}
    for c in held:
        if c.id in done:
            continue
        if time.time() > deadline:
            print("BUDGET REACHED, rerun to resume"); break
        r = run_case(c, llm, PinnedOnly(card), tracer, "pinned-only")
        r.pop("_steps")
        rows.append(r)
        json.dump(state, open(state_path, "w"))
        print(f"[pinned-only] {c.id} truth={r['truth']} final={r['final']} {'OK' if r['correct'] else 'MISS'} tok={r['total_tokens']}", flush=True)
    print(json.dumps(summarize(rows)))


if __name__ == "__main__":
    main()
