"""Re-send recorded steps to Meko conversations for selected conditions (an agent_id bug had dropped them), delete empty ones for the rest."""
import json, sys, time, os
from .meko import Meko
KEEP = set(os.environ.get("KEEP", "full-context,meko+pinned+lessons-v2").split(","))
BUDGET = time.time() + float(os.environ.get("HINDSIGHT_BUDGET_S", "90"))
rows = [json.loads(l) for l in open("runs/trace-MEKO.jsonl")]
runs = {}
for r in rows:
    d = runs.setdefault(r["run_id"], {"run": None, "steps": [], "res": None})
    if r["type"] == "run": d["run"] = r
    elif r["type"] == "step": d["steps"].append(r)
    elif r["type"] == "result": d["res"] = r
done_path = "runs/backfill-done.json"
done = set(json.load(open(done_path))) if os.path.exists(done_path) else set()
m = Meko(); m.connect()
for rid, d in runs.items():
    if rid in done or not d["res"] or not d["res"].get("conversation_id"): continue
    if time.time() > BUDGET: print("BUDGET"); break
    cond, conv = d["run"]["condition"], d["res"]["conversation_id"]
    try:
        if cond in KEEP:
            if rid.startswith("meko+pinned+lessons-v2-h-030"):  # polluted by a probe message: recreate
                m.call("conversation_delete", conversation_id=conv, agent_id="pipeline")
                c = m.call("conversation_create", agent_id="pipeline", title=f"h-030 [{cond}]", run_id=rid, metadata={"case_id": "h-030", "condition": cond})
                conv = (c.get("data", c)).get("id") or (c.get("data", c)).get("conversation_id")
            for s in d["steps"]:
                m.call("conversation_add_message", conversation_id=conv, agent_id="pipeline", input=s["prompt_digest"],
                       output=json.dumps(s["output"]), reasoning=str(s["output"].get("rationale", "")),
                       plan=[f"{c['source']}:{c['id']}" for c in s["context"]][:4] or ["no-context"],
                       metadata={"step": s["step"], "role": s["agent"], "condition": cond})
                u = s["usage"]
                m.call("track_token_usage", conversation_id=conv, name=s["agent"], input_tokens=u["input_tokens"],
                       output_tokens=u["output_tokens"], total_tokens=u["total_tokens"], model=u["model"])
        else:
            m.call("conversation_delete", conversation_id=conv, agent_id="pipeline")
        done.add(rid); json.dump(sorted(done), open(done_path, "w"))
    except Exception as e:
        print("ERR", rid, str(e)[:200]); 
print(len(done), "of", len(runs))
