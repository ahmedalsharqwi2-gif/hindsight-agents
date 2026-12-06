"""OFFLINE DEV STUB ONLY. Imitates the few Meko tools we call, with keyword overlap search, so the pipeline can
be debugged without a Meko account. Results produced with it are never reported (experiment.py marks them DEV)."""
from __future__ import annotations

import re
import uuid
from .scenario import HANDBOOK

_tok = lambda s: set(re.findall(r"[a-z0-9\-]+", s.lower()))


class DevLocalMeko:
    datapack_id = "dev-local"

    def __init__(self):
        self.kb = [{"id": k, "text": v} for k, v in HANDBOOK.items()]
        self.mem = []
        self.calls = []

    def call(self, tool, **a):
        self.calls.append({"tool": tool, "seconds": 0.0})
        if tool == "context_search":
            q = _tok(a["query"])
            def score(t): return len(q & _tok(t)) / (1 + len(_tok(t)) ** 0.5)
            res = {"knowledge_base": [], "memory": [], "conversation": []}
            if a.get("force_source") in (None, "knowledge_base", "knowledge"):
                res["knowledge_base"] = [dict(id=d["id"], text=d["text"], score=score(d["text"])) for d in self.kb]
            if a.get("force_source") is None:
                res["memory"] = [dict(id=m["id"], text=m["text"], score=score(m["text"])) for m in self.mem]
            for k in res:
                res[k] = sorted(res[k], key=lambda r: -r["score"])[: a.get("limit", 5)]
            return res
        if tool == "memory_add":
            i = uuid.uuid4().hex[:8]
            self.mem.append({"id": i, "text": a["text"]})
            return {"results": [{"id": i}]}
        if tool == "conversation_create":
            return {"conversation_id": uuid.uuid4().hex[:8]}
        return {}
