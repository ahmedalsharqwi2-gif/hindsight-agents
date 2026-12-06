"""Baseline condition on its own (no Meko needed): whole handbook in every prompt."""
import json, os, sys
from .context import FullHandbook
from .experiment import summarize
from .llm import LLM
from .pipeline import Tracer, run_case
from .scenario import make_cases
n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
out = os.environ.get("HINDSIGHT_OUT", "runs"); os.makedirs(out, exist_ok=True)
held = make_cases(n, 11 + 1000)
for c in held: c.id = "h" + c.id[4:]
llm, tr, ctx, rows = LLM(), Tracer(f"{out}/trace-baseline.jsonl"), FullHandbook(), []
for c in held:
    r = run_case(c, llm, ctx, tr, "full-context"); r.pop("_steps"); rows.append(r)
    print(c.id, r["truth"], r["final"], "OK" if r["correct"] else "MISS", r["total_tokens"], flush=True)
json.dump({"summary": summarize(rows), "results": rows}, open(f"{out}/baseline.json", "w"), indent=1)
print(json.dumps(summarize(rows)))
