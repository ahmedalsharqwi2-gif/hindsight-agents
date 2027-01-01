"""Run one purchase request through the three agents and record a full decision trace."""
from __future__ import annotations

import json
import os
import time
import uuid

from .agents import SYSTEM, build_prompt, context_query
from .chain import GENESIS, seal
from .scenario import Case

ROLES = ["intake", "policy", "approver"]
KEYS = ["category", "vendor", "amount", "currency", "billing", "prior_30d_usd", "flight_hours", "flight_class",
        "emergency_outage", "related_party"]


def intake_matches(got: dict, truth: dict) -> list[str]:
    bad = []
    for k in KEYS:
        a, b = got.get(k), truth.get(k)
        if k in ("amount", "prior_30d_usd", "flight_hours"):
            try:
                ok = abs(float(a or 0) - float(b or 0)) < 0.5
            except (TypeError, ValueError):
                ok = False
        elif k in ("emergency_outage", "related_party"):
            ok = bool(a) == bool(b)
        elif k == "flight_class":
            ok = (a or "") == (b or "")
        else:
            ok = str(a).lower() == str(b).lower()
        if not ok:
            bad.append(k)
    return bad


class Tracer:
    """Writes every step to a local JSONL file and, if a Meko client is given, to a Meko conversation.

    Each line is hash-chained (see hindsight/chain.py): `prev` is the previous line's hash and
    `h` is the hash of this line's content. `python -m hindsight.blackbox check` verifies it.
    """

    def __init__(self, path: str, meko=None, mirror: bool = True, chain: bool = True):
        self.path, self.meko, self.mirror = path, meko, mirror and meko is not None
        self.chain = chain
        self._prev = GENESIS if chain else None
        if chain and os.path.exists(path):
            # resume an existing trace: continue from its head rather than starting a second chain
            with open(path, "r", encoding="utf-8") as fh:
                last = None
                for raw in fh:
                    if raw.strip():
                        last = raw
                if last:
                    try:
                        self._prev = json.loads(last).get("h") or GENESIS
                    except json.JSONDecodeError:
                        self._prev = GENESIS
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def start(self, run_id: str, case: Case, condition: str, mirror: bool | None = None) -> str | None:
        self._w({"type": "run", "run_id": run_id, "case_id": case.id, "condition": condition, "text": case.text, "t": time.time()})
        if not (self.mirror if mirror is None else mirror):
            return None
        r = self.meko.call("conversation_create", agent_id="pipeline", title=f"{case.id} [{condition}]", run_id=run_id,
                           metadata={"case_id": case.id, "condition": condition})
        d = r.get("data", r)
        return d.get("conversation_id") or d.get("id")

    def step(self, run_id: str, conv_id, rec: dict):
        self._w({"type": "step", "run_id": run_id, **rec})
        if not (self.mirror and conv_id):
            return
        self.meko.call("conversation_add_message", conversation_id=conv_id, agent_id="pipeline",
                       input=rec["prompt_digest"], output=json.dumps(rec["output"]),
                       reasoning=str(rec["output"].get("rationale", "")),
                       plan=[f"{c['source']}:{c['id']}" for c in rec["context"]][:4],
                       metadata={"step": rec["step"], "role": rec["agent"], "condition": rec["condition"]})
        u = rec["usage"]
        self.meko.call("track_token_usage", conversation_id=conv_id, name=rec["agent"], input_tokens=u["input_tokens"],
                       output_tokens=u["output_tokens"], total_tokens=u["total_tokens"], model=u["model"])

    def end(self, run_id: str, result: dict):
        self._w({"type": "result", "run_id": run_id, **result})

    def _w(self, obj):
        if self.chain:
            obj = seal(obj, self._prev)
            self._prev = obj["h"]
        with open(self.path, "a") as f:
            f.write(json.dumps(obj, default=str) + "\n")


class StepFailed(RuntimeError):
    """Raised on purpose by the resume demo, to stop a run after a given step."""


def run_case(case: Case, llm, ctx, tracer: Tracer, condition: str, feedback_hook=None,
             start: dict | None = None, checkpointer=None, fail_at: int | None = None,
             run_id: str | None = None) -> dict:
    """Run one decision. `start` resumes from a checkpoint: finished steps are restored, not re-run."""
    start = start or {}
    resumed = bool(start)
    run_id = start.get("run_id") or run_id or f"{condition}-{case.id}-{uuid.uuid4().hex[:6]}"
    conv = tracer.start(run_id, case, condition, mirror=False if resumed else None)
    if resumed:
        conv = start.get("conversation_id") or conv
    upstream: dict = dict(start.get("upstream") or {})
    steps: list[dict] = []
    tot_in = int(start.get("input_tokens") or 0)
    tot_out = int(start.get("output_tokens") or 0)
    calls = int(start.get("llm_calls") or 0)
    restored = 0
    if resumed:
        for rec in start.get("steps") or []:
            tracer.step(run_id, None, dict(rec, restored_from_memory=start.get("memory_id")))
            steps.append(rec)
            restored += 1
    first = int(start.get("step", -1)) + 1
    for n, agent in enumerate(ROLES):
        if n < first:
            continue
        q = context_query(agent, case.text, upstream)
        items = ctx.get(q, agent, conv, upstream.get('intake')) if hasattr(ctx, 'pop_usage') else ctx.get(q, agent, conv)
        extra = ctx.pop_usage() if hasattr(ctx, 'pop_usage') else None
        prompt = build_prompt(agent, case.text, upstream, items)
        out, usage = llm.generate_json(SYSTEM[agent], prompt)
        upstream[agent] = out
        rec = {"step": n, "agent": agent, "condition": condition, "query": q, "context": items, "prompt": prompt,
               "prompt_digest": prompt[:1500], "output": out, "usage": usage}
        if extra and extra["calls"]:
            rec["planner_usage"] = extra
        tracer.step(run_id, conv, rec)
        steps.append(rec)
        tot_in += usage["input_tokens"]; tot_out += usage["output_tokens"]; calls += 1
        if extra:
            tot_in += extra["input_tokens"]; tot_out += extra["output_tokens"]; calls += extra["calls"]
        if checkpointer:
            checkpointer.save(n, {"case_id": case.id, "condition": condition, "upstream": upstream, "steps": steps,
                                  "conversation_id": conv, "input_tokens": tot_in, "output_tokens": tot_out,
                                  "llm_calls": calls})
        if fail_at is not None and n >= fail_at:
            raise StepFailed(f"stopped after step {n} ({agent}) on purpose, to show the resume")
    final = str(upstream["approver"].get("decision", "")).strip().upper()
    res = {
        "run_id": run_id, "case_id": case.id, "condition": condition, "final": final, "truth": case.truth_label,
        "correct": final == case.truth_label,
        "intake_bad_fields": intake_matches(upstream["intake"], case.truth_fields),
        "policy_label": str(upstream["policy"].get("proposed_label", "")).upper(),
        "input_tokens": tot_in, "output_tokens": tot_out, "total_tokens": tot_in + tot_out, "llm_calls": calls,
        "conversation_id": conv, "tags": case.tags,
        "resumed": resumed, "restored_steps": restored, "checkpoint_memory_id": start.get("memory_id"),
    }
    tracer.end(run_id, res)
    res["_steps"] = steps
    return res
