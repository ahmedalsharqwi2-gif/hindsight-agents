"""Variant: the pinned rule card fetched from Meko, not from a local file.

The card is stored in the datapack as the knowledge document `pinned-rule-card.md`.
This variant runs the same held-out cases with the rules coming from
`knowledgebase_search` on that document. Nothing is read from the local card file:
if the fetch returns nothing, the agents run with no rules at all and the case is
recorded that way.

The fetch is deliberately dumb, because a decision should not depend on a clever
query: two fixed queries are tried in order and the first hit from the card
document is used. What each fetch returned is recorded per case in
`docs/results/meko-card-fetch.json`, so anyone can check whether the rules the
agents saw really came from Meko.
"""
from __future__ import annotations

import os

DEFAULT_CARD_DOCUMENT_ID = "36501142-d831-43f0-b56b-e81c3eac3013"
FETCH_QUERIES = (
    "approval thresholds effective USD amount rule card",
    "POL-01 Purpose applies to all Northwind purchases",
)


class MekoCardFetch:
    name = "meko-card-fetch"

    def __init__(self, meko, conversation_id: str, document_id: str | None = None, limit: int = 10):
        self.meko = meko
        self.conversation_id = conversation_id
        self.document_id = document_id or os.environ.get("HINDSIGHT_CARD_DOCUMENT_ID") or DEFAULT_CARD_DOCUMENT_ID
        self.limit = limit
        self._card: str | None = None
        self._fetched_for: str | None = None
        self.fetches: list[dict] = []

    # the pipeline calls pop_usage() when it exists; this variant makes no model calls of its own
    def pop_usage(self) -> dict:
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "calls": 0}

    def start_case(self, case_id: str) -> None:
        """Fetch once per decision: the card is the same document for every case."""
        self._fetched_for = case_id

    def _fetch(self) -> str:
        tried = []
        for q in FETCH_QUERIES:
            res = self.meko.call("knowledgebase_search", query=q, datapack_id=self.meko.datapack_id,
                                 conversation_id=self.conversation_id, limit=self.limit)
            hits = res.get("results") if isinstance(res, dict) else []
            mine = [h for h in hits or [] if h.get("document_id") == self.document_id and h.get("chunk_text")]
            tried.append({"query": q, "hits": len(hits or []), "card_hits": len(mine)})
            if mine:
                text = "\n\n".join(h["chunk_text"] for h in mine)
                self.fetches.append({"queries": tried, "chars": len(text), "chunks": len(mine)})
                return text
        self.fetches.append({"queries": tried, "chars": 0, "chunks": 0})
        return ""

    def get(self, query: str, agent: str, conv_id=None, fields=None):
        if agent == "intake":
            return []
        if self._card is None:
            self._card = self._fetch()
        if not self._card:
            return []
        return [{"source": "meko_knowledge", "id": "pinned-rule-card.md", "score": None, "text": self._card}]
