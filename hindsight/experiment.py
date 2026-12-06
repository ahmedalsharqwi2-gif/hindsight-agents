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


def eval_key(k: str):
    role, rest = json.loads(k)
    return (role, tuple(rest) if isinstance(rest, list) else rest)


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
    results: dict[str, list] = {"full-context": [], "meko-retrieval": [], "train": [], "meko+lessons": [], "meko+pinned": [], "meko+pinned+lessons": [], "meko+lessons-v2": [], "meko+pinned+lessons-v2": []}
    state_path = f"{OUT}/state-{label}.json"
    state = json.load(open(state_path)) if os.path.exists(state_path) else {}
    results.update(state.get("results", {}))
    deadline = time.time() + float(os.environ.get("HINDSIGHT_BUDGET_S", "100"))  # tool calls are time-limited; rerun resumes

    lessons: list[dict] = state.get("lessons", [])
    lessons_conv = state.get("lessons_conv")
    if not lessons_conv:
        lc = meko.call("conversation_create", agent_id="lesson-exchange", title="lesson exchange", metadata={"purpose": "lessons"})
        lessons_conv = (lc.get("data", lc)).get("conversation_id") or (lc.get("data", lc)).get("id")
    per_key: dict = {tuple(json.loads(k)) if False else eval_key(k): v for k, v in state.get("per_key", {}).items()}


    def save():
        json.dump({"results": results, "lessons": lessons, "per_key": {json.dumps(k): v for k, v in per_key.items()},
                   "lessons_conv": lessons_conv}, open(state_path, "w"))

    def go(conds, cases, key, ctx, cond_name, hook=None):
        done = {r["case_id"] for r in results[key]}
        for c in cases:
            if c.id in done:
                continue
            if time.time() > deadline:
                save(); print("BUDGET REACHED, rerun to resume"); raise SystemExit(0)
            r = run_case(c, llm, ctx, tracer, cond_name)
            steps = r.pop("_steps")
            results[key].append(r)
            print(f"[{cond_name}] {c.id} truth={r['truth']} final={r['final']} {'OK' if r['correct'] else 'MISS'} tok={r['total_tokens']}", flush=True)
            if hook:
                hook(c, r, steps)
            save()

    if not a.skip_baseline:
        go(None, held, "full-context", FullHandbook(), "full-context")
    go(None, held, "meko-retrieval", MekoContext(meko, lessons=False, llm=llm), "meko-retrieval")

    def learn(c, r, steps):
        for role, why in classify_failure(r, c):
            key = (role, tuple(sorted(r["intake_bad_fields"])) if role == "intake" else c.truth_label)
            if per_key.get(key, 0) >= 2:
                continue
            step = next(s for s in steps if s["agent"] == role)
            les, _ = write_lesson(llm, role, c, step, why)
            stored = store_lesson(meko, role, les, c, lessons_conv)
            if stored:
                per_key[key] = per_key.get(key, 0) + 1
                lessons.append(stored)
                print(f"   + lesson ({role}): {stored['text'][:110]}", flush=True)

    go(None, train, "train", MekoContext(meko, lessons=True, llm=llm), "train", hook=learn)
    if not os.path.exists(f"{OUT}/indexed-{label}"):
        time.sleep(8)  # let Meko index the new memories
        open(f"{OUT}/indexed-{label}", "w").write("1")
    go(None, held, "meko+lessons", MekoContext(meko, lessons=True, llm=llm), "meko+lessons")

    from .pinned import build_card, PinnedMeko
    card = build_card(llm, f"{OUT}/pinned_card.txt")
    go(None, held, "meko+pinned", PinnedMeko(meko, False, llm, card), "meko+pinned")
    go(None, held, "meko+pinned+lessons", PinnedMeko(meko, True, llm, card), "meko+pinned+lessons")

    # v2: lesson retrieval fixed (earlier lesson variants never actually surfaced a lesson, see README)
    go(None, held, "meko+lessons-v2", MekoContext(meko, lessons=True, llm=llm), "meko+lessons-v2")
    go(None, held, "meko+pinned+lessons-v2", PinnedMeko(meko, True, llm, card), "meko+pinned+lessons-v2")

    summary = {k: summarize(v) for k, v in results.items() if v}
    out = {"backend": label, "model": llm.model, "seed": a.seed, "summary": summary, "lessons": lessons,
           "results": results, "meko_calls": len(meko.calls)}
    with open(f"{OUT}/experiment-{label}.json", "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
