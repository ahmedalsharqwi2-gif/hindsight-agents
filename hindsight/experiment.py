"""A/B/C experiment on the same held-out requests.

  full-context     whole handbook in every prompt, no Meko
  meko-retrieval   Meko context_search over the handbook (knowledge base only)
  meko+lessons     same retrieval plus the lessons agents wrote into shared memory

Order: held-out runs for full-context and meko-retrieval happen BEFORE any lesson exists. Then a training set is
run with audit feedback, lessons are written, then the held-out set is run again with lessons visible.
"""
from __future__ import annotations

import argparse
import json
import os
import time

from .context import FullHandbook, MekoContext
from .lessons import classify_failure, store_lesson, write_lesson
from .llm import LLM
from .pipeline import Tracer, run_case
from .scenario import make_cases

OUT = os.environ.get("HINDSIGHT_OUT", "runs")


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    return {
        "n": n, "accuracy": round(sum(r["correct"] for r in rows) / n, 3) if n else None,
        "correct": sum(r["correct"] for r in rows),
        "mean_input_tokens": round(sum(r["input_tokens"] for r in rows) / n, 1) if n else None,
        "mean_output_tokens": round(sum(r["output_tokens"] for r in rows) / n, 1) if n else None,
        "mean_total_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1) if n else None,
        "llm_calls": sum(r["llm_calls"] for r in rows),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=int, default=24)
    ap.add_argument("--heldout", type=int, default=30)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--dev", action="store_true", help="offline stub instead of Meko; results are labelled DEV")
    ap.add_argument("--skip-baseline", action="store_true")
    a = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    llm = LLM()
    if a.dev:
        from .devlocal import DevLocalMeko
        meko = DevLocalMeko()
    else:
        from .meko import Meko
        meko = Meko()
        meko.connect()
    label = "DEV" if a.dev else "MEKO"
    train = make_cases(a.train, a.seed)
    held = make_cases(a.heldout, a.seed + 1000)
    for c in held:
        c.id = "h" + c.id[4:]
    for c in train:
        c.id = "t" + c.id[4:]
    trace_path = f"{OUT}/trace-{label}.jsonl"
    tracer = Tracer(trace_path, meko)
    results: dict[str, list] = {"full-context": [], "meko-retrieval": [], "train": [], "meko+lessons": []}

    def go(conds, cases, key, ctx, cond_name, hook=None):
        for c in cases:
            r = run_case(c, llm, ctx, tracer, cond_name)
            steps = r.pop("_steps")
            results[key].append(r)
            print(f"[{cond_name}] {c.id} truth={r['truth']} final={r['final']} {'OK' if r['correct'] else 'MISS'} tok={r['total_tokens']}", flush=True)
            if hook:
                hook(c, r, steps)

    if not a.skip_baseline:
        go(None, held, "full-context", FullHandbook(), "full-context")
    go(None, held, "meko-retrieval", MekoContext(meko, lessons=False), "meko-retrieval")

    lessons: list[dict] = []
    per_key: dict = {}

    def learn(c, r, steps):
        for role, why in classify_failure(r, c):
            key = (role, tuple(sorted(r["intake_bad_fields"])) if role == "intake" else c.truth_label)
            if per_key.get(key, 0) >= 2:
                continue
            step = next(s for s in steps if s["agent"] == role)
            les, _ = write_lesson(llm, role, c, step, why)
            stored = store_lesson(meko, role, les, c)
            if stored:
                per_key[key] = per_key.get(key, 0) + 1
                lessons.append(stored)
                print(f"   + lesson ({role}): {stored['text'][:110]}", flush=True)

    go(None, train, "train", MekoContext(meko, lessons=True), "train", hook=learn)
    time.sleep(5)  # let Meko index the new memories
    go(None, held, "meko+lessons", MekoContext(meko, lessons=True), "meko+lessons")

    summary = {k: summarize(v) for k, v in results.items() if v}
    out = {"backend": label, "model": llm.model, "seed": a.seed, "summary": summary, "lessons": lessons,
           "results": results, "meko_calls": len(meko.calls)}
    with open(f"{OUT}/experiment-{label}.json", "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
