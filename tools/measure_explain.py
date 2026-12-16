"""The two-minute test, as a study you can actually run and audit.

The published judging focus for this theme is: "can a judge who has never seen the system
explain one decision from its trace within 2 minutes?" That is a measurement, so it gets a
protocol, a randomised assignment, a stopwatch, and a results table that includes the people
who failed.

    python3 -m tools.measure_explain prepare  --trace docs/results/trace-MEKO.jsonl --n 8 --seed 7
    # hand each participant their own page from study/forms/, time them, fill study/score.csv
    python3 -m tools.measure_explain analyse  --score study/score.csv

Two arms, same decision:
  receipt  the decision receipt page (what the product shows)
  raw      the recorded trace, pretty-printed JSON, every field (what an engineer reads today)

Assignment is random with a fixed seed and recorded, so the arms can be checked. The stimulus
pages contain no instructions and no hint of the answer: the participant gets the page and the
question, and nothing else. Scoring is done by the experimenter against the audit answer, which
is printed on a separate sheet the participant never sees.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import statistics

from hindsight import blackbox, serve

ARMS = ("receipt", "raw")

PROTOCOL = """# Two-minute test: protocol

Read this once before the first participant. Do not improvise; the point is that someone else
could repeat it.

## Who
People who are not software engineers and have not seen this project. Eight is the minimum we
will report; twelve is the target. Record for each person only: an ID, their role in one or two
words ("accountant", "teacher", "sales"), and which arm they were assigned. No names, no
contact details, nothing that identifies them.

## What each participant gets
One page, on your screen, opened for them. Nothing else: no repo, no README, no explanation from
you. Half get the receipt page, half get the raw trace, assigned at random by the prepare step.

## What you say, word for word
> "This is a record of a decision an AI system made. Please tell me: what did it decide, why did
> it decide that, and was it right? Take as long as you need, but I will stop you at five
> minutes. I cannot answer questions about it."

Then say nothing else. If they ask a question, repeat: "I can't answer questions about it."

## Timing
Start the stopwatch when the page appears on screen. Stop it when they finish their answer or
when you stop them at 300 seconds. Record whole seconds. If they give up, record 300 and
`correct=no`.

## Scoring correctness
You score, not them, using the audit sheet: the correct answer is the `audit says` value. Their
answer is correct if they name that decision (or its plain meaning, e.g. "the department head
has to approve") and give a reason that matches a rule the system cited. Close is not correct.
Record what they said, in their words, in the notes column.

## What we report
Median seconds per arm, the count correct per arm, and every failure with its note. If the
receipt arm is not clearly faster, we say so in the submission.
"""


def _participant_page(store, run_id: str, arm: str) -> str:
    if arm == "receipt":
        body = serve.receipt_body(store, run_id, raw_inline=False) or "<p>missing run</p>"
        # The receipt page names the audit answer; a participant must not see it before answering.
        return _neutral(f"Decision {run_id}", _strip_verdict(body))
    run = store.runs[run_id]
    dump = json.dumps({"run": run.get("run"), "steps": run.get("steps")}, indent=2, ensure_ascii=False)
    return _neutral(f"Recorded trace {run_id}", f"<pre>{serve.e(dump)}</pre>")


def _neutral(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8><title>Study stimulus</title>"
        f"<style>{serve.CSS}</style></head><body><main><h1>{serve.e(title)}</h1>{body}</main></body></html>"
    )


VERDICT_PHRASES = ("audit says", "matches the audit rule", "does not match the audit rule", "audit says")


def _strip_verdict(body: str) -> str:
    """Remove the audit verdict from a receipt page used as a stimulus.

    The participant needs the decision itself (that is what they are asked to explain) but not
    the verdict, or the task collapses into reading a badge. The retrieved passages stay: the
    answer is genuinely in there among the rules, which is the point of the exercise.
    """
    import re

    body = re.sub(r"<div>audit says</div><div>.*?</div>", "", body, flags=re.S)
    body = re.sub(r"<span class='badge (ok|bad)'>[^<]*</span>", "", body)
    body = re.sub(r"<div>trace</div><div>.*?</div>", "<div>trace</div><div>hash chain status withheld from participant</div>", body, flags=re.S)
    return body


def prepare(trace: str, out: str, n: int, seed: int) -> None:
    store = serve.Store(trace)
    runs = [
        rid for rid, r in store.runs.items()
        if r.get("result") and r.get("run") and r["run"].get("condition") == "pinned-only"
    ]
    runs.sort()
    if len(runs) < 2:
        raise SystemExit("need at least two pinned-only runs with results")
    rng = random.Random(seed)
    # Balanced arms, randomly ordered, over a fixed shuffled list of decisions, so both arms see
    # comparable cases and the assignment can be checked afterwards.
    decisions = runs[:]
    rng.shuffle(decisions)
    arms = [ARMS[i % 2] for i in range(n)]
    rng.shuffle(arms)
    rows = []
    for i in range(n):
        arm = arms[i]
        run_id = decisions[i % len(decisions)]
        pid = f"p{i+1:02d}"
        rows.append({"participant_id": pid, "arm": arm, "run_id": run_id})
    os.makedirs(os.path.join(out, "forms"), exist_ok=True)
    for row in rows:
        html = _participant_page(store, row["run_id"], row["arm"])
        with open(os.path.join(out, "forms", f"{row['participant_id']}.html"), "w") as fh:
            fh.write(html)
    with open(os.path.join(out, "assignments.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["participant_id", "arm", "run_id"])
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(out, "score.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["participant_id", "arm", "run_id", "role", "seconds", "correct", "notes"])
        w.writeheader()
        for row in rows:
            w.writerow({**row, "role": "", "seconds": "", "correct": "", "notes": ""})
    with open(os.path.join(out, "answer_key.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["participant_id", "run_id", "audit_says", "final"])
        w.writeheader()
        for row in rows:
            res = store.runs[row["run_id"]]["result"]
            w.writerow({"participant_id": row["participant_id"], "run_id": row["run_id"],
                        "audit_says": res.get("truth"), "final": res.get("final")})
    with open(os.path.join(out, "PROTOCOL.md"), "w") as fh:
        fh.write(PROTOCOL)
    # Guard: a receipt stimulus must never show the verdict, or the task is trivial.
    leaks = []
    for row in rows:
        if row["arm"] != "receipt":
            continue
        page = open(os.path.join(out, "forms", f"{row['participant_id']}.html")).read()
        if any(phrase in page for phrase in VERDICT_PHRASES):
            leaks.append(row["participant_id"])
    print(f"prepared {n} participants in {out} (seed {seed})")
    print(f"arms: receipt={sum(1 for r in rows if r['arm']=='receipt')} raw={sum(1 for r in rows if r['arm']=='raw')}")
    if leaks:
        print(f"WARNING: stimulus pages leak the audit answer: {leaks}")
    print("next: run the study with PROTOCOL.md, fill score.csv, then `analyse`")


def analyse(score_csv: str) -> None:
    rows = [r for r in csv.DictReader(open(score_csv)) if str(r.get("seconds", "")).strip()]
    if not rows:
        raise SystemExit("score.csv has no timed rows yet")
    by_arm: dict[str, list[dict]] = {a: [] for a in ARMS}
    for r in rows:
        by_arm.setdefault(r["arm"], []).append(r)
    print(f"{'arm':8} {'n':>3} {'median s':>9} {'mean s':>8} {'correct':>8}")
    summary = {}
    for arm, items in by_arm.items():
        if not items:
            continue
        secs = [float(i["seconds"]) for i in items]
        ok = sum(1 for i in items if str(i.get("correct", "")).lower() in ("y", "yes", "1", "true"))
        print(f"{arm:8} {len(items):>3} {statistics.median(secs):>9.0f} {statistics.mean(secs):>8.1f} {ok}/{len(items):>6}")
        summary[arm] = {"n": len(items), "median_seconds": statistics.median(secs),
                        "mean_seconds": round(statistics.mean(secs), 1), "correct": ok}
    fails = [r for r in rows if str(r.get("correct", "")).lower() not in ("y", "yes", "1", "true")]
    if fails:
        print("\nfailures (reported, not dropped):")
        for r in fails:
            print(f"  {r['participant_id']} {r['arm']} {r['seconds']}s: {r.get('notes','')}")
    if "receipt" in summary and "raw" in summary:
        delta = summary["raw"]["median_seconds"] - summary["receipt"]["median_seconds"]
        print(f"\nmedian difference: raw minus receipt = {delta:.0f} s")
        if delta <= 0:
            print("The receipt arm is not faster in this sample. Report that as the result.")
    print("\nmarkdown for RESULTS.md:")
    print("| Arm | n | Median seconds | Correct |")
    print("|---|---|---|---|")
    for arm, s in summary.items():
        print(f"| {arm} | {s['n']} | {s['median_seconds']:.0f} | {s['correct']}/{s['n']} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--trace", default="docs/results/trace-MEKO.jsonl")
    p.add_argument("--out", default="study")
    p.add_argument("--n", type=int, default=8)
    p.add_argument("--seed", type=int, default=7)
    a = sub.add_parser("analyse")
    a.add_argument("--score", default="study/score.csv")
    args = ap.parse_args()
    if args.cmd == "prepare":
        prepare(args.trace, args.out, args.n, args.seed)
    else:
        analyse(args.score)


if __name__ == "__main__":
    main()
