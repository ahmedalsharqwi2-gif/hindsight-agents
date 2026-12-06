"""Context providers. Both feed the same agents; only the way context is chosen differs."""
from __future__ import annotations

import json
from .scenario import HANDBOOK, load_distractors


def normalize_search(res) -> list[dict]:
    """Flatten a Meko context_search result into [{source,id,score,text}].

    Result buckets are named memory / knowledge_base / conversation (see Meko docs).
    """
    items: list[dict] = []
    if not isinstance(res, dict):
        return items
    root = res.get("data", res)
    if isinstance(root.get("results"), dict):
        root = root["results"]
    for bucket in ("memory", "knowledge_base", "conversation"):
        b = root.get(bucket)
        if isinstance(b, dict):
            b = b.get("results") or b.get("items") or []
        for r in b or []:
            if not isinstance(r, dict):
                continue
            text = r.get("memory") or r.get("chunk_text") or r.get("text") or r.get("content") or r.get("chunk") or json.dumps(r)[:500]
            items.append({"source": bucket, "id": r.get("id") or r.get("memory_id") or r.get("document_id") or "",
                          "score": r.get("score"), "text": text,
                          "kind": (r.get("metadata") or {}).get("kind", "") if isinstance(r.get("metadata"), dict) else ""})
    return items


class FullHandbook:
    """Baseline: put the whole handbook in the prompt, every call."""
    name = "full-context"

    def __init__(self, extra_docs: dict | None = None):
        self.docs = dict(HANDBOOK)
        self.docs.update(load_distractors() if extra_docs is None else extra_docs)

    def get(self, query: str, agent: str, conv_id=None):
        if agent == "intake":  # intake only parses text; nothing to look up without lessons
            return []
        text = "\n\n".join(f"## {k}\n{v}" for k, v in sorted(self.docs.items()))
        return [{"source": "handbook", "id": "full", "score": None, "text": text}]


PLANNER_SYS = ("You help a purchasing policy agent look things up. Given structured purchase request fields, write 3 short, "
               "general questions about company policy whose answers are needed to decide the approval label. Questions must be "
               "plain natural language about policy topics (no vendor names, no numbers). Return JSON {\"questions\": [str, str, str]}.")
INTAKE_QUERY = "lessons for extracting purchase request fields: currency, monthly price, earlier orders, outage, related party"


class MekoContext:
    """Retrieval through Meko context_search. lessons=False limits to the knowledge base.

    The policy agent first plans 3 short policy questions (one small LLM call, counted in the token totals),
    then runs them against Meko. The approver reuses what the policy step retrieved. Reason: context_search
    applies a distance floor, so long queries stuffed with names and numbers return nothing.
    """

    def __init__(self, meko, lessons: bool, llm=None, k: int = 4):
        self.meko, self.lessons, self.k, self.llm = meko, lessons, k, llm
        self.name = "meko+lessons" if lessons else "meko-retrieval"
        self.usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "calls": 0}
        self._cache: dict = {}

    def pop_usage(self) -> dict:
        u, self.usage = self.usage, {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "calls": 0}
        return u

    def _search(self, q, agent, conv_id, source=None):
        args = {"query": q, "agent_id": agent, "limit": self.k, "conversation_id": conv_id}
        if source:
            args["force_source"] = source
        items = normalize_search(self.meko.call("context_search", **args))
        # lessons are never taken from this search: they come only from _lessons(), so condition B cannot see them
        items = [i for i in items if i["source"] == "knowledge_base" and not i["text"].startswith("LESSON (")]
        return items

    def _lessons(self, text, agent, conv_id, n=2):
        """Promoted lessons live in the datapack knowledge base. context_search's distance floor hides them,
        so read them with knowledgebase_search (keyword+vector), keeping only this role's lessons."""
        r = self.meko.call("knowledgebase_search", query=f"LESSON ({agent}) {text}", conversation_id=conv_id)
        out = []
        for h in (r.get("results") or []) if isinstance(r, dict) else []:
            mf = h.get("metadata_filters") or {}
            if h.get("chunk_text", "").startswith("LESSON (") and mf.get("agent_id") == agent:
                out.append({"source": "memory", "id": h.get("id"), "score": h.get("rerank_score"), "text": h["chunk_text"]})
        return out[:n]

    def get(self, query: str, agent: str, conv_id=None, fields: dict | None = None):
        if agent == "intake":
            return self._lessons(INTAKE_QUERY, agent, conv_id) if self.lessons else []
        if agent == "approver" and conv_id in self._cache:
            base, qs = self._cache[conv_id]
            return base + (self._lessons(qs, agent, conv_id) if self.lessons else [])
        out, u = self.llm.generate_json(PLANNER_SYS, "Request fields: " + json.dumps(fields or {}))
        for k in ("input_tokens", "output_tokens", "total_tokens"):
            self.usage[k] += u[k]
        self.usage["calls"] += 1
        seen, items = set(), []
        for q in (out.get("questions") or [])[:3]:
            for it in self._search(q, agent, conv_id, "knowledge_base"):
                key = it["text"][:120]
                if key not in seen:
                    seen.add(key); items.append(it)
        qs = " ".join((out.get("questions") or [])[:3])
        self._cache[conv_id] = (items, qs)
        return items + (self._lessons(qs, agent, conv_id) if self.lessons else [])
