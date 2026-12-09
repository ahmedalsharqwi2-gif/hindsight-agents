#!/usr/bin/env python3
"""Build docs/explore.html: every recorded decision in one condition, with the
exact `why` output and the retrieved passages, generated offline from the trace.

    python3 -m tools.build_explorer            # writes docs/explore.html

Nothing here calls a model or the network. It reuses the same functions the CLI
uses (blackbox.load, blackbox.explain), so the page cannot drift from the tool.
"""
from __future__ import annotations

import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hindsight import blackbox  # noqa: E402

CONDITION = "meko+pinned+lessons-v2"
TRACE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "docs", "results", "trace-MEKO.jsonl")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "docs", "explore.html")


def decision_text(step: dict) -> str:
    o = step["output"]
    if step["agent"] == "intake":
        keys = ("category", "vendor", "amount", "currency", "billing", "prior_30d_usd")
        return "read the request as " + json.dumps({k: o.get(k) for k in keys})
    if step["agent"] == "policy":
        rules = ", ".join(o.get("applicable_rules", [])) or "no rules"
        return f"applied {rules}; effective USD {o.get('effective_usd')}; proposed {o.get('proposed_label')}"
    return f"decided {o.get('decision')}: {o.get('rationale')}"


def build() -> dict:
    runs = blackbox.load(TRACE)
    picked = []
    for rid, run in runs.items():
        if not run["result"] or not run["run"]:
            continue
        if run["run"].get("condition") != CONDITION:
            continue
        res = run["result"]
        steps = []
        for s in run["steps"]:
            steps.append({
                "agent": s["agent"],
                "query": s["query"],
                "what": decision_text(s),
                "tokens_in": s["usage"]["input_tokens"],
                "tokens_out": s["usage"]["output_tokens"],
                "passages": [{
                    "source": c.get("source"),
                    "id": c.get("id"),
                    "score": c.get("score"),
                    "text": str(c.get("text", "")),
                } for c in s["context"]],
            })
        picked.append({
            "run_id": rid,
            "case": run["run"]["text"],
            "final": res["final"],
            "truth": res["truth"],
            "correct": bool(res["correct"]),
            "tokens": res["total_tokens"],
            "calls": res["llm_calls"],
            "why": blackbox.explain(run),
            "steps": steps,
        })
    picked.sort(key=lambda r: (r["correct"], r["run_id"]))
    return {
        "condition": CONDITION,
        "count": len(picked),
        "correct": sum(1 for r in picked if r["correct"]),
        "runs": picked,
    }


CSS = """
:root{--ink:#1b1f24;--ink2:#57606a;--line:#d8dee4;--bg:#f6f8fa;--teal:#1a7f64;--red:#a40e26;--sand:#f4efec}
*{box-sizing:border-box}
body{margin:0;font:15px/1.6 -apple-system,BlinkMacSystemFont,Segoe UI,system-ui,sans-serif;color:var(--ink);background:#fff}
header{max-width:1180px;margin:0 auto;padding:28px 20px 8px}
h1{font-size:1.6rem;margin:0 0 6px}
.sub{color:var(--ink2);max-width:820px}
.wrap{max-width:1180px;margin:0 auto;padding:12px 20px 60px;display:grid;grid-template-columns:320px 1fr;gap:22px;align-items:start}
@media(max-width:900px){.wrap{grid-template-columns:1fr}}
.list{border:1px solid var(--line);border-radius:12px;overflow:hidden;position:sticky;top:16px;max-height:76vh;display:flex;flex-direction:column}
.list h2{font-size:.8rem;letter-spacing:.08em;text-transform:uppercase;color:var(--ink2);margin:0;padding:12px 14px;border-bottom:1px solid var(--line);background:var(--bg)}
.items{overflow:auto}
.item{display:flex;gap:10px;align-items:flex-start;width:100%;text-align:left;border:0;border-bottom:1px solid var(--line);background:#fff;padding:10px 14px;font:inherit;cursor:pointer}
.item:hover{background:var(--bg)}
.item[aria-current=true]{background:#eef6f3;box-shadow:inset 3px 0 0 var(--teal)}
.item .mark{flex:none;width:18px;height:18px;border-radius:50%;margin-top:3px;font-size:11px;line-height:18px;text-align:center;color:#fff;font-weight:700}
.ok{background:var(--teal)}.bad{background:var(--red)}
.item .t{font-size:13px;color:var(--ink)}
.item .m{font-size:11px;color:var(--ink2);font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
main{min-width:0}
.card{border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:18px}
.card h3{margin:0 0 10px;font-size:1.05rem}
.req{background:var(--bg);border-radius:8px;padding:10px 12px;font-style:italic;margin:0 0 14px}
.verdict{display:inline-block;padding:3px 12px;border-radius:999px;font-size:13px;font-weight:600;margin-bottom:12px}
.verdict.ok{background:#dafbe1;color:#116329}.verdict.bad{background:#ffebe9;color:#a40e26}
pre.why{background:#0f1720;color:#e6edf3;border-radius:10px;padding:14px 16px;overflow:auto;font:12.5px/1.55 ui-monospace,SFMono-Regular,Menlo,monospace;white-space:pre-wrap}
.step{border-left:3px solid #8250df;padding:2px 0 2px 12px;margin:14px 0}
.who{font-weight:600}.tok{float:right;font-weight:400;font-size:12px;color:var(--ink2)}
.q{color:var(--ink2);font-size:13px}
details{margin-top:6px}
summary{cursor:pointer;font-size:13px;color:var(--teal)}
.psg{background:var(--bg);border-radius:6px;padding:8px 10px;margin:6px 0;font-size:12.5px;white-space:pre-wrap}
.psg b{font-family:ui-monospace,monospace}
code{background:var(--bg);padding:1px 5px;border-radius:4px;font-size:.92em}
.note{background:var(--sand);border-radius:10px;padding:14px 16px;color:#3d3739;font-size:14px}
.note b{color:var(--ink)}
a{color:#0b6bcb}
"""

JS = """
const DATA = __DATA__;
const items = document.getElementById('items');
const main = document.getElementById('main');
function esc(s){const d=document.createElement('div');d.textContent=s;return d.innerHTML;}
function render(i){
  const r = DATA.runs[i];
  document.querySelectorAll('.item').forEach((el,j)=>el.setAttribute('aria-current', j===i ? 'true':'false'));
  const steps = r.steps.map(s=>{
    const ps = s.passages.length ? `<details><summary>Show the ${s.passages.length} retrieved passage${s.passages.length===1?'':'s'} (full text)</summary>` +
      s.passages.map(p=>`<div class="psg"><b>${esc(String(p.source))}</b> id=${esc(String(p.id))} score=${esc(String(p.score))}<br>${esc(p.text)}</div>`).join('') + `</details>` : '';
    return `<div class="step"><div class="who">${esc(s.agent)} agent <span class="tok">${s.tokens_in} in / ${s.tokens_out} out tokens</span></div>` +
      `<div class="q">looked up: ${esc(s.query.slice(0,110))}</div><div>${esc(s.what)}</div>${ps}</div>`;
  }).join('');
  main.innerHTML = `<div class="card"><h3>${esc(r.run_id)}</h3>` +
    `<div class="verdict ${r.correct?'ok':'bad'}">${esc(r.final)} &middot; audit says ${esc(r.truth)} &middot; ${r.correct?'match':'MISMATCH'}</div>` +
    `<div class="req">${esc(r.case)}</div>${steps}` +
    `<div class="q" style="margin-top:10px">Total ${r.tokens} tokens across ${r.calls} model calls.</div></div>` +
    `<div class="card"><h3>What the tool prints for this run</h3><pre class="why">${esc(r.why)}</pre>` +
    `<div class="q" style="margin-top:10px">Same text as <code>python3 -m hindsight.blackbox why ${esc(r.run_id)} --trace docs/results/trace-MEKO.jsonl</code></div></div>`;
  location.hash = String(i);
}
DATA.runs.forEach((r,i)=>{
  const b = document.createElement('button');
  b.className='item'; b.type='button';
  b.innerHTML = `<span class="mark ${r.correct?'ok':'bad'}">${r.correct?'✓':'✕'}</span><span><span class="t">${esc(r.case.slice(0,72))}${r.case.length>72?'…':''}</span><br><span class="m">${esc(r.run_id)}</span></span>`;
  b.addEventListener('click',()=>render(i));
  items.appendChild(b);
});
const start = Math.min(DATA.runs.length-1, Math.max(0, parseInt(location.hash.replace('#',''),10) || 0));
render(start);
"""


def page(data: dict) -> str:
    n, ok = data["count"], data["correct"]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hindsight Agents — every recorded decision, explained</title>
<style>{CSS}</style></head><body>
<header>
  <h1>Every recorded decision, explained from its own trace</h1>
  <p class="sub">All {n} held-out decisions in the <code>{html.escape(data['condition'])}</code> condition ({ok}/{n} match the rule engine). Pick one on the left: you get the steps it took, the passages it retrieved with their ids and scores, and the exact text <code>blackbox why</code> prints for that run. This page is generated offline from <code>docs/results/trace-MEKO.jsonl</code> by <code>python3 -m tools.build_explorer</code>; no model call, no network, no Meko call.</p>
</header>
<div class="wrap">
  <aside class="list"><h2>{ok} of {n} match the rule engine</h2><div class="items" id="items"></div></aside>
  <main id="main"></main>
</div>
<script>{JS.replace('__DATA__', json.dumps(data, ensure_ascii=False))}</script>
</body></html>
"""


if __name__ == "__main__":
    data = build()
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page(data))
    print(f"wrote {OUT}: {data['count']} decisions, {data['correct']} correct, {os.path.getsize(OUT)} bytes")
