"""Black box: explain a decision in plain words, and replay it from any step.

  python -m hindsight.blackbox why  <run_id> --trace runs/trace-MEKO.jsonl
  python -m hindsight.blackbox replay <run_id> --from 1 --without-lessons --trace ...
  python -m hindsight.blackbox report --trace ... --out report.html [--limit 12]
"""
from __future__ import annotations

import argparse
import html
import json
import uuid

from .agents import SYSTEM, build_prompt
from .llm import LLM

ROLES = ["intake", "policy", "approver"]


def load(trace_path: str) -> dict:
    runs: dict = {}
    for line in open(trace_path):
        o = json.loads(line)
        r = runs.setdefault(o["run_id"], {"steps": [], "run": None, "result": None})
        if o["type"] == "run":
            r["run"] = o
        elif o["type"] == "step":
            r["steps"].append(o)
        elif o["type"] == "result":
            r["result"] = o
    return runs


def lesson_items(step: dict) -> list[dict]:
    return [c for c in step["context"] if c.get("source") == "memory" or str(c.get("text", "")).startswith("LESSON (")]


def explain(run: dict) -> str:
    """Deterministic plain-language account built only from the recorded trace (no model call)."""
    res, steps = run["result"], run["steps"]
    lines = [f"Request: {run['run']['text']}", ""]
    for s in steps:
        o = s["output"]
        ctx = s["context"]
        srcs = {}
        for c in ctx:
            srcs[c["source"]] = srcs.get(c["source"], 0) + 1
        lines.append(f"Step {s['step']+1}, {s['agent']} agent:")
        lines.append(f"  looked up: \"{s['query'][:110]}\"; got {len(ctx)} item(s) ({', '.join(f'{v} {k}' for k, v in srcs.items()) or 'none'})")
        if s["agent"] == "intake":
            lines.append(f"  understood the request as: {json.dumps({k: o.get(k) for k in ('category','vendor','amount','currency','billing','prior_30d_usd')})}")
        elif s["agent"] == "policy":
            lines.append(f"  rules applied: {', '.join(o.get('applicable_rules', [])) or 'none'}; effective USD {o.get('effective_usd')}; proposed {o.get('proposed_label')}")
        else:
            lines.append(f"  decided {o.get('decision')}: {o.get('rationale')}")
        used = lesson_items(s)
        for l in used:
            lines.append(f"  read a lesson written by an earlier agent: \"{l['text'][:160]}\"")
        lines.append(f"  cost: {s['usage']['input_tokens']} tokens in, {s['usage']['output_tokens']} out")
    lines += ["", f"Final decision: {res['final']}. Audit says: {res['truth']} ({'matches' if res['correct'] else 'does NOT match'}).",
              f"Total tokens for this decision: {res['total_tokens']} across {res['llm_calls']} model calls."]
    return "\n".join(lines)


def replay(run: dict, llm: LLM, from_step: int, without_lessons=False, inject: str | None = None) -> dict:
    """Re-run the agents from `from_step` using the recorded earlier outputs and recorded context."""
    upstream: dict = {}
    for s in run["steps"]:
        if s["step"] < from_step:
            upstream[s["agent"]] = s["output"]
    text = run["run"]["text"]
    new_steps = []
    for s in run["steps"]:
        if s["step"] < from_step:
            continue
        ctx = [c for c in s["context"] if not (without_lessons and c in lesson_items(s))]
        if inject and s["step"] == from_step:
            ctx = ctx + [{"source": "memory", "id": "injected", "score": None, "text": inject}]
        prompt = build_prompt(s["agent"], text, upstream, ctx)
        out, usage = llm.generate_json(SYSTEM[s["agent"]], prompt)
        upstream[s["agent"]] = out
        new_steps.append({"step": s["step"], "agent": s["agent"], "old": s["output"], "new": out, "usage": usage})
    return {"from_step": from_step, "without_lessons": without_lessons, "steps": new_steps,
            "old_final": run["result"]["final"], "new_final": str(upstream["approver"].get("decision", "")).upper()}


def counterfactual(run: dict, llm: LLM) -> dict | None:
    first = next((s["step"] for s in run["steps"] if lesson_items(s)), None)
    if first is None:
        return None
    return replay(run, llm, first, without_lessons=True)


def to_html(runs: list[tuple[str, dict, dict | None]], title: str) -> str:
    css = ("body{font:15px/1.5 system-ui;max-width:900px;margin:2rem auto;color:#1a1a1a}h1{font-size:1.5rem}"
           ".card{border:1px solid #ddd;border-radius:10px;padding:14px 18px;margin:16px 0}.ok{color:#0a7a3d}.bad{color:#b3261e}"
           "pre{white-space:pre-wrap;background:#f6f6f6;padding:10px;border-radius:8px}.cf{background:#fff7e0;padding:8px 12px;border-radius:8px}")
    out = [f"<html><meta charset=utf-8><style>{css}</style><h1>{html.escape(title)}</h1>"]
    for rid, run, cf in runs:
        res = run["result"]
        cls = "ok" if res["correct"] else "bad"
        out.append(f"<div class=card><b>{html.escape(rid)}</b> <span class={cls}>{res['final']} (audit: {res['truth']})</span>")
        out.append(f"<pre>{html.escape(explain(run))}</pre>")
        if cf:
            changed = cf["old_final"] != cf["new_final"]
            out.append(f"<div class=cf><b>Replay without the lesson:</b> final decision would be {cf['new_final']} instead of "
                       f"{cf['old_final']} ({'the lesson changed the outcome' if changed else 'same outcome, the lesson was not decisive'}).</div>")
        out.append("</div>")
    return "".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["why", "replay", "report"])
    ap.add_argument("run_id", nargs="?")
    ap.add_argument("--trace", required=True)
    ap.add_argument("--from", dest="from_step", type=int, default=0)
    ap.add_argument("--without-lessons", action="store_true")
    ap.add_argument("--inject")
    ap.add_argument("--out", default="report.html")
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--condition", default="meko+pinned+lessons")
    a = ap.parse_args()
    runs = load(a.trace)
    if a.cmd == "why":
        print(explain(runs[a.run_id]))
    elif a.cmd == "replay":
        r = replay(runs[a.run_id], LLM(), a.from_step, a.without_lessons, a.inject)
        print(json.dumps(r, indent=1))
    else:
        llm = LLM()
        allr = [(k, v) for k, v in runs.items() if v["result"] and v["run"]["condition"] == a.condition]
        misses = [x for x in allr if not x[1]["result"]["correct"]]
        hits = [x for x in allr if x[1]["result"]["correct"]]
        pick = (misses + hits)[: a.limit]  # misses first: an audit report must show failures
        rows = [(k, v, counterfactual(v, llm)) for k, v in pick]
        n_ok = sum(1 for _, v in allr if v["result"]["correct"])
        title = f"Decision audit report ({a.condition}: {n_ok}/{len(allr)} correct; {len(misses)} misses shown first)"
        open(a.out, "w").write(to_html(rows, title))
        print(f"wrote {a.out} with {len(rows)} decisions")


if __name__ == "__main__":
    main()
