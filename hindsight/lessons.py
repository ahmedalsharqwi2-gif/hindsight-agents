"""Lesson exchange: an agent that got a case wrong writes a short, general lesson into shared memory."""
from __future__ import annotations

import json

from .scenario import Case

SYS = ("You write short, GENERAL lessons for a team of AI agents after a review shows one of them was wrong. "
       "The lesson must help on future requests of the same kind, so do not mention the specific vendor name, person or "
       "exact numbers from this case unless the number is a policy constant. Format: 'When <situation>, <what to do>.' "
       "One or two sentences. Return JSON: {\"lesson\": str, \"rule\": \"POL-xx or empty\"}.")


def write_lesson(llm, role: str, case: Case, step: dict, why: str):
    prompt = (f"Agent role: {role}\nRequest: {case.text}\nThe agent's output: {json.dumps(step['output'])}\n"
              f"Audit result: correct label {case.truth_label}. Reason: {case.truth_reason}\n"
              f"What went wrong: {why}\nWrite the lesson.")
    out, usage = llm.generate_json(SYS, prompt)
    return out, usage


def classify_failure(res: dict, case: Case) -> list[tuple[str, str]]:
    """Which agents to ask for a lesson. Rule: first agent whose output was wrong, plus the final decision maker."""
    fails = []
    if res["intake_bad_fields"]:
        fails.append(("intake", f"it extracted these fields wrongly: {res['intake_bad_fields']}"))
    if res["policy_label"] != case.truth_label:
        fails.append(("policy", f"it proposed {res['policy_label']} but the correct label was {case.truth_label}"))
    if res["final"] != case.truth_label:
        fails.append(("approver", f"it decided {res['final']} but the correct label was {case.truth_label}"))
    return fails


def store_lesson(meko, role: str, lesson: dict, case: Case, conv_id: str, promote: bool = True) -> dict | None:
    text = lesson.get("lesson", "").strip()
    if not text:
        return None
    meta = {"kind": "lesson", "role": role, "rule": lesson.get("rule", ""), "learned_from": case.id}
    r = meko.call("memory_add", text=f"LESSON ({role}): {text}", agent_id=role, conversation_id=conv_id, metadata=meta)
    d = r.get("data", r)
    ids = []
    for x in (d.get("results") or d.get("memories") or [d]):
        if isinstance(x, dict) and (x.get("id") or x.get("memory_id")):
            ids.append(x.get("id") or x.get("memory_id"))
    out = {"text": text, "role": role, "rule": lesson.get("rule", ""), "memory_ids": ids, "from": case.id, "promoted": False}
    if promote and ids:
        meko.call("memory_promote", memory_ids=ids, agent_id=role, conversation_id=conv_id)
        out["promoted"] = True
    return out
