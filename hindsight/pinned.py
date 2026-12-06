"""Variant D: a pinned 'rule card' (distilled once by the LLM from the full document set, amortised) plus Meko retrieval."""
import os, json
from .context import MekoContext, FullHandbook

CARD_SYS = ("You distil a company purchasing policy handbook into a compact decision card for approval agents. Keep every "
            "rule id (POL-xx), threshold, currency rate, label and exception exactly as written. Drop anything unrelated to "
            "purchase approval. Plain text, as short as possible without losing a rule. No preamble.")

def build_card(llm, path):
    if os.path.exists(path):
        return open(path).read()
    docs = FullHandbook().docs
    text = "\n\n".join(f"## {k}\n{v}" for k, v in sorted(docs.items()))
    import urllib.request
    # generate_json expects JSON; ask for {"card": str}
    out, u = llm.generate_json(CARD_SYS + ' Return JSON {"card": str}.', text)
    card = out["card"] if isinstance(out.get("card"), str) else json.dumps(out["card"])
    open(path, "w").write(card)
    json.dump(u, open(path + ".usage.json", "w"))
    return card

class PinnedMeko(MekoContext):
    def __init__(self, meko, lessons, llm, card, k=2):
        super().__init__(meko, lessons, llm=llm, k=k)
        self.card = card
        self.name = "meko+pinned" + ("+lessons" if lessons else "")

    def get(self, query, agent, conv_id=None, fields=None):
        items = super().get(query, agent, conv_id, fields)
        if agent == "intake":
            return items
        return [{"source": "pinned", "id": "card", "score": None, "text": self.card}] + items
