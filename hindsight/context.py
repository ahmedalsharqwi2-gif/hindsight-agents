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
    for bucket in ("memory", "knowledge_base", "conversation"):
        b = root.get(bucket)
        if isinstance(b, dict):
            b = b.get("results") or b.get("items") or []
        for r in b or []:
            if not isinstance(r, dict):
                continue
            text = r.get("memory") or r.get("text") or r.get("content") or r.get("chunk") or json.dumps(r)[:500]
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

    def get(self, query: str, agent: str):
        if agent == "intake":  # intake only parses text; nothing to look up without lessons
            return []
        text = "\n\n".join(f"## {k}\n{v}" for k, v in sorted(self.docs.items()))
        return [{"source": "handbook", "id": "full", "score": None, "text": text}]


class MekoContext:
    """Retrieval through Meko context_search. lessons=False limits to the knowledge base."""

    def __init__(self, meko, lessons: bool, k: int = 5):
        self.meko, self.lessons, self.k = meko, lessons, k
        self.name = "meko+lessons" if lessons else "meko-retrieval"

    def get(self, query: str, agent: str):
        if agent == "intake" and not self.lessons:
            return []
        args = {"query": query, "agent_id": agent, "limit": self.k}
        if not self.lessons:
            args["force_source"] = "knowledge_base"
        elif agent == "intake":
            args["force_source"] = "memory"
        res = self.meko.call("context_search", **args)
        items = normalize_search(res)
        if not self.lessons:  # condition B must never see lessons, whichever bucket they landed in
            items = [i for i in items if i["source"] == "knowledge_base" and not i["text"].startswith("LESSON (")]
        return items[: self.k * 2]
