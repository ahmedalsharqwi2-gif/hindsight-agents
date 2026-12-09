"""Black box: explain a decision in plain words, and replay it from any step.

  python -m hindsight.blackbox why  <run_id> --trace runs/trace-MEKO.jsonl
  python -m hindsight.blackbox replay <run_id> --from 1 --without-lessons --trace ...
  python -m hindsight.blackbox report --trace ... --out report.html [--limit 12] [--live-replay]
  python -m hindsight.blackbox check --trace ...   (offline structural check of every recorded run, plus the hash chain)

`why` and `report` are OFFLINE: they read only the recorded trace, need no API key, and make no model call.
`replay` and `report --live-replay` are LIVE: they call the model again from recorded state (a local counterfactual
re-execution, not a Meko resume) and cost new tokens. A single replay is one sample of a stochastic model, not proof of cause.
"""
from __future__ import annotations

import argparse
import html
import json, re
import uuid

from .agents import SYSTEM, build_prompt
from .chain import verify as verify_chain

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


def check_trace(run: dict) -> list[str]:
    """Structural consistency check of one recorded run. Returns a list of problems (empty = consistent).
    This catches a missing, duplicated or reordered step, a final answer that differs from the approver step,
    a wrong correct flag, and a rule id cited by the policy or approver step that never appears in anything
    retrieved in the run. It reads the run as recorded; whether the recording itself was edited is answered by
    the hash chain, which `check` verifies separately (see hindsight/chain.py for what that does and does not prove)."""
    problems = []
    steps, res = run.get("steps") or [], run.get("result")
    if not run.get("run"):
        problems.append("no run record")
    if not res:
        problems.append("no result record")
    if [s.get("step") for s in steps] != [0, 1, 2]:
        problems.append(f"step numbers are {[s.get('step') for s in steps]}, expected [0, 1, 2]")
    if [s.get("agent") for s in steps] != ["intake", "policy", "approver"]:
        problems.append(f"agent order is {[s.get('agent') for s in steps]}, expected intake, policy, approver")
    if problems or not res:
        return problems
    out = steps[2].get("output") or {}
    if out.get("decision") != res.get("final"):
        problems.append(f"result says {res.get('final')} but the approver step decided {out.get('decision')}")
    if bool(res.get("correct")) != (res.get("final") == res.get("truth")):
        problems.append("the correct flag does not match final == truth")
    seen = " ".join(json.dumps(c) for s in steps for c in s.get("context", []))
    cited = {r for r in (steps[1].get("output") or {}).get("applicable_rules", []) if re.fullmatch(r"POL-\d+", str(r))}
    cited |= set(re.findall(r"POL-\d+", str(out.get("rationale", ""))))
    for rule in sorted(cited):
        if rule not in seen:
            problems.append(f"{rule} is cited but nothing retrieved in this run contains it")
    return problems


def replay(run: dict, llm, from_step: int, without_lessons=False, inject: str | None = None) -> dict:
    """Re-run the agents from `from_step` using the recorded earlier outputs and recorded context."""
    if not isinstance(from_step, int) or not 0 <= from_step < len(ROLES):
        raise ValueError(f"--from must be 0 (intake), 1 (policy) or 2 (approver), got {from_step!r}")
    if len(run.get("steps", [])) < len(ROLES) or not run.get("run") or not run.get("result"):
        raise ValueError("this run is incomplete in the trace and cannot be replayed")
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


def counterfactual(run: dict, llm) -> dict | None:
    first = next((s["step"] for s in run["steps"] if lesson_items(s)), None)
    if first is None:
        return None
    return replay(run, llm, first, without_lessons=True)


def _steps_html(run: dict) -> str:
    out = []
    for s in run["steps"]:
        o = s["output"]
        if s["agent"] == "intake":
            what = "Understood the request as " + html.escape(json.dumps({k: o.get(k) for k in ("category", "vendor", "amount", "currency", "billing")}))
        elif s["agent"] == "policy":
            what = f"Applied {html.escape(', '.join(o.get('applicable_rules', [])) or 'no rules')}; effective USD {html.escape(str(o.get('effective_usd')))}; proposed <b>{html.escape(str(o.get('proposed_label')))}</b>"
        else:
            what = f"Decided <b>{html.escape(str(o.get('decision')))}</b>: {html.escape(str(o.get('rationale')))}"
        lessons = "".join(f"<div class=lesson>Read lesson from an earlier agent: {html.escape(str(l['text'])[:170])}</div>" for l in lesson_items(s))
        n = len(s["context"])
        passages = "".join(f"<div class=psg><b>{html.escape(str(c.get('source')))}</b> id={html.escape(str(c.get('id')))} score={html.escape(str(c.get('score')))}<br>{html.escape(str(c.get('text','')))}</div>" for c in s["context"])
        details = f"<details><summary>Show the {n} retrieved passage{'s' if n != 1 else ''} (full text)</summary>{passages}</details>" if n else ""
        out.append(f"<div class=step><div class=who>Step {html.escape(str(s['step']+1))} &middot; {html.escape(str(s['agent']))} agent <span class=tok>{html.escape(str(s['usage']['input_tokens']))} in / {html.escape(str(s['usage']['output_tokens']))} out tokens</span></div>"
                   f"<div class=q>Looked up: {html.escape(str(s['query'])[:110])} ({n} item{'s' if n != 1 else ''})</div><div>{what}</div>{lessons}{details}</div>")
    return "".join(out)


def to_html(runs: list[tuple[str, dict, dict | None]], title: str) -> str:
    css = ("body{font:15px/1.55 -apple-system,Segoe UI,system-ui,sans-serif;max-width:920px;margin:2rem auto;padding:0 16px;color:#1b1f24;background:#fafbfc}"
           "h1{font-size:1.5rem;margin-bottom:4px}.sub{color:#57606a;margin-bottom:20px}"
           ".card{background:#fff;border:1px solid #d8dee4;border-radius:12px;padding:16px 20px;margin:18px 0;box-shadow:0 1px 2px rgba(0,0,0,.04)}"
           ".head{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}.id{font-family:ui-monospace,monospace;font-size:12px;color:#57606a}"
           ".pill{padding:3px 12px;border-radius:999px;font-weight:600;font-size:13px}.ok{background:#dafbe1;color:#116329}.bad{background:#ffebe9;color:#a40e26}"
           ".req{background:#f6f8fa;border-radius:8px;padding:10px 12px;margin:10px 0;font-style:italic}"
           ".step{border-left:3px solid #8250df;padding:4px 0 4px 12px;margin:10px 0}.who{font-weight:600}.tok{float:right;font-weight:400;font-size:12px;color:#57606a}"
           ".q{color:#57606a;font-size:13px}.lesson{background:#fff8c5;border-radius:6px;padding:4px 8px;margin-top:4px;font-size:13px}"
           ".psg{background:#f6f8fa;border-radius:6px;padding:6px 8px;margin:4px 0;font-size:12px;white-space:pre-wrap}.cf{background:#ddf4ff;border-radius:8px;padding:8px 12px;margin-top:10px}.foot{color:#57606a;font-size:13px;margin-top:8px}")
    out = [f"<html><meta charset=utf-8><title>{html.escape(title)}</title><style>{css}</style><h1>Decision audit report</h1><div class=sub>{html.escape(title)}. Built only from the recorded trace, no model call.</div>"]
    for rid, run, cf in runs:
        res = run["result"]
        cls = "ok" if res["correct"] else "bad"
        verdict = f"{html.escape(str(res['final']))} &middot; audit says {html.escape(str(res['truth']))} &middot; {'match' if res['correct'] else 'MISMATCH'}"
        out.append(f"<div class=card><div class=head><span class=id>{html.escape(rid)}</span><span class='pill {cls}'>{verdict}</span></div>")
        out.append(f"<div class=req>{html.escape(str(run['run']['text']))}</div>{_steps_html(run)}")
        if cf:
            changed = cf["old_final"] != cf["new_final"]
            out.append(f"<div class=cf><b>Live replay without the lessons (new model calls, not part of the recorded trace):</b> {html.escape(str(cf['new_final']))} instead of {html.escape(str(cf['old_final']))} "
                       f"({'different answer in this one sample' if changed else 'same answer'}). One sample of a stochastic model does not prove the lessons caused the original answer.</div>")
        out.append(f"<div class=foot>Total {html.escape(str(res['total_tokens']))} tokens across {html.escape(str(res['llm_calls']))} model calls.</div></div>")
    return "".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["why", "replay", "report", "check"])
    ap.add_argument("run_id", nargs="?")
    ap.add_argument("--trace", required=True)
    ap.add_argument("--from", dest="from_step", type=int, default=0)
    ap.add_argument("--without-lessons", action="store_true")
    ap.add_argument("--strict", action="store_true", help="check: exit 1 when any run has a problem")
    ap.add_argument("--inject")
    ap.add_argument("--out", default="report.html")
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--condition", default="meko+pinned+lessons")
    ap.add_argument("--live-replay", action="store_true", help="also call the model for a without-lessons replay (needs GEMINI_API_KEYS)")
    a = ap.parse_args()
    runs = load(a.trace)
    if a.cmd == "check":
        bad = {k: check_trace(v) for k, v in runs.items() if v["result"] or v["steps"]}
        bad = {k: v for k, v in bad.items() if v}
        for k, v in bad.items():
            print(k, "; ".join(v))
        print(f"checked {len(runs)} runs, {len(bad)} with problems")
        ch = verify_chain(a.trace)
        if ch["chained"] == 0:
            print(f"hash chain: not present in {a.trace} (written before the chain existed)")
        elif ch["ok"]:
            print(f"hash chain: {ch['lines']} lines verified, head {ch['head'][:16]}")
        else:
            print(f"hash chain: BROKEN, first problem at line {ch['first_bad']}")
            for p in ch["problems"][:10]:
                print(f"  {p}")
        raise SystemExit(1 if ((bad or not ch["ok"]) and a.strict) else 0)
    if a.cmd == "why":
        print(explain(runs[a.run_id]))
    elif a.cmd == "replay":
        from .llm import LLM
        r = replay(runs[a.run_id], LLM(), a.from_step, a.without_lessons, a.inject)
        print(json.dumps(r, indent=1))
    else:
        llm = None
        if a.live_replay:
            from .llm import LLM
            llm = LLM()
        allr = [(k, v) for k, v in runs.items() if v["result"] and v["run"]["condition"] == a.condition]
        misses = [x for x in allr if not x[1]["result"]["correct"]]
        hits = [x for x in allr if x[1]["result"]["correct"]]
        pick = (misses + hits)[: a.limit]  # misses first: an audit report must show failures
        rows = [(k, v, counterfactual(v, llm) if llm else None) for k, v in pick]
        n_ok = sum(1 for _, v in allr if v["result"]["correct"])
        title = f"Decision audit report ({a.condition}: {n_ok}/{len(allr)} correct; {len(misses)} misses shown first)"
        open(a.out, "w").write(to_html(rows, title))
        print(f"wrote {a.out} with {len(rows)} decisions")


if __name__ == "__main__":
    main()
