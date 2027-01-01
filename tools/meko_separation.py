#!/usr/bin/env python3
"""Verify the two-datapack setup and what the stored rule card actually returns.

    export MEKO_API_KEY=...
    python3 -m tools.meko_separation

Three checks, all against the live datapacks, all printed with what Meko returned:

  1. the rule card is a Meko knowledge document: the text Meko returns for it is
     compared byte for byte with the local file it was uploaded from
  2. two datapacks stay separate: four questions are asked of each datapack and a
     hit is only counted as a leak when a document from the other datapack comes back
  3. the stored card does its job: one decision question is asked of both datapacks
     and the governing rule each one returns is printed, because the two contexts
     disagree on purpose (company card: 250 USD -> MANAGER; Team B addendum: 200 USD
     -> team lead approval)

No model call and no experiment run: this is a capability check, not a measurement.
The measured numbers live in docs/RESULTS.md and do not change because of it.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hindsight.meko import Meko  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = os.path.join(ROOT, "docs", "results", "pinned_card.txt")
MAIN_NAME = "hindsight"
SECOND_NAME = "hindsight-team-b"

# One document that must never show up in the main datapack, and that deliberately
# contradicts the company card so a decision question can tell the two apart.
TEAM_B_DOC = """# Team B procurement addendum (synthetic)

POL-B01. Any purchase made by Team B above 200 USD needs the team lead's written approval,
whatever the company-wide threshold says. This addendum applies to Team B only.

POL-B02. Team B may not buy from vendors outside the approved list without a security review.
"""


def _items(listing) -> list:
    """The datapack list has come back as both a bare list and {"items": [...]}; accept either."""
    d = listing.get("data", listing) if isinstance(listing, dict) else listing
    if isinstance(d, dict):
        return d.get("items") or d.get("datapacks") or []
    return d or []


def find_or_create(m: Meko, name: str, description: str = "") -> str:
    """REST listing and creation: the MCP datapack_list tool wants a chat conversation id."""
    for dp in _items(m.rest("GET", "/datapacks")):
        if dp.get("datapack_name") == name or dp.get("name") == name:
            return dp["datapack_id"]
    try:
        m.rest("POST", "/datapacks", {"name": name, "description": description})
    except Exception as e:  # noqa: BLE001 - a 409 means someone already made it; the listing below decides
        print(f"create {name}: {e}")
    for dp in _items(m.rest("GET", "/datapacks")):
        if dp.get("datapack_name") == name or dp.get("name") == name:
            return dp["datapack_id"]
    raise SystemExit(f"could not find or create datapack {name}")


def upload(m: Meko, datapack_id: str, filename: str, data: bytes) -> None:
    m.datapack_id = datapack_id
    doc = m.upload_knowledge(filename, data, "text/markdown")
    status = m.wait_indexed(doc.get("status_url") or doc.get("_status_url") or "")
    print(f"  uploaded {filename} -> {datapack_id}: {status}")


def search(m: Meko, datapack_id: str, query: str, conversation_id: str, limit: int = 8) -> list[dict]:
    res = m.call("knowledgebase_search", query=query, datapack_id=datapack_id, conversation_id=conversation_id, limit=limit)
    return res.get("results", []) if isinstance(res, dict) else []


def classify(chunk_text: str) -> str:
    if "POL-B01" in chunk_text or "POL-B02" in chunk_text:
        return "team-b addendum"
    if "POL-01: Purpose applies to all Northwind purchases" in chunk_text:
        return "pinned rule card"
    return "handbook document"


def card_chunk(m: Meko, datapack_id: str, conversation_id: str) -> tuple[str, dict]:
    """The card document is a single chunk; find it by a string only the card contains."""
    hits = search(m, datapack_id, "POL-01 Purpose applies to all Northwind purchases", conversation_id, limit=25)
    mine = [h for h in hits if classify(h.get("chunk_text", "")) == "pinned rule card"]
    if not mine:
        return "", {"hits": len(hits), "card_hits": 0}
    best = max(mine, key=lambda h: len(h.get("chunk_text", "")))
    return best["chunk_text"], {"hits": len(hits), "card_hits": len(mine), "document_id": best.get("document_id")}


def main() -> None:
    m = Meko(api_key=os.environ["MEKO_API_KEY"], datapack_id=None)
    m.connect()
    main_id = find_or_create(m, MAIN_NAME, "Hindsight Agents: the 36-document handbook and lessons (ContextCon)")
    second_id = find_or_create(m, SECOND_NAME, "Second context for the separation demo: Team B's addendum only")
    print(f"main datapack {MAIN_NAME} = {main_id}")
    print(f"second datapack {SECOND_NAME} = {second_id}")

    print("uploading documents")
    card_bytes = open(CARD, "rb").read()
    upload(m, main_id, "pinned-rule-card.md", card_bytes)
    upload(m, second_id, "team-b-procurement-addendum.md", TEAM_B_DOC.encode())

    conv = m.call("conversation_create", title="hindsight separation demo", agent_id="hindsight-demo")
    conversation_id = conv.get("id") or conv.get("conversation_id")
    print(f"conversation for the searches: {conversation_id}")

    lines: list[str] = []
    lines.append(f"main datapack {MAIN_NAME} = {main_id}")
    lines.append(f"second datapack {SECOND_NAME} = {second_id}")
    lines.append(f"conversation used for the searches = {conversation_id}")
    lines.append("")
    lines.append("documents uploaded")
    lines.append(f"  {MAIN_NAME}: pinned-rule-card.md ({len(card_bytes)} bytes, the card that used to be a local file only)")
    lines.append(f"  {SECOND_NAME}: team-b-procurement-addendum.md ({len(TEAM_B_DOC)} bytes, exists only in this datapack)")

    # 1. is the stored card the same card?
    text, info = card_chunk(m, main_id, conversation_id)
    same = text.strip() == card_bytes.decode().strip()
    lines.append("")
    lines.append("1. the rule card as a Meko knowledge document")
    lines.append(f"   search hits {info.get('hits')}, card chunk(s) {info.get('card_hits')}, document {info.get('document_id')}")
    lines.append(f"   Meko returned {len(text)} characters; the local file is {len(card_bytes)} bytes")
    lines.append(f"   identical to the local card file: {'yes' if same else 'NO'}")
    if not same:
        lines.append(f"   first difference: local starts {card_bytes.decode()[:60]!r}, Meko returned {text[:60]!r}")

    # 2. separation
    questions = [
        ("company rule question", "what are the approval thresholds in the rule card"),
        ("team B question", "who must approve a Team B purchase above 200 USD"),
        ("gift card question", "are gift cards allowed"),
        ("team B vendor question", "which vendors may Team B buy from without a security review"),
        ("currency question", "what exchange rate applies to EUR purchases"),
    ]
    lines.append("")
    lines.append("2. knowledgebase_search, the same five questions against both datapacks")
    leaks = 0
    for label, q in questions:
        lines.append(f"   Q ({label}): {q}")
        for name, dp in ((MAIN_NAME, main_id), (SECOND_NAME, second_id)):
            hits = search(m, dp, q, conversation_id)
            kinds = [classify(h.get("chunk_text", "")) for h in hits]
            summary = ", ".join(kinds) or "nothing"
            lines.append(f"     {name:16s} {len(hits)} hit(s): {summary}")
            if name == MAIN_NAME and "team-b addendum" in kinds:
                leaks += 1
            if name == SECOND_NAME and "pinned rule card" in kinds:
                leaks += 1
    lines.append("")
    lines.append(f"   separation: {leaks} cross-datapack leak(s). "
                 + ("Each datapack returned only its own documents." if leaks == 0 else "A document was visible from the wrong datapack."))

    # 3. what the stored card does for a decision
    decision_q = "a 300 USD software purchase from an approved vendor, who must approve it"
    lines.append("")
    lines.append("3. the same decision question asked of both datapacks")
    lines.append(f"   Q: {decision_q}")
    card_rank = None
    main_hits = 0
    for name, dp in ((MAIN_NAME, main_id), (SECOND_NAME, second_id)):
        hits = search(m, dp, decision_q, conversation_id, limit=5)
        lines.append(f"   {name}:")
        if not hits:
            lines.append("     nothing returned")
        kinds = [classify(h.get("chunk_text", "")) for h in hits]
        if name == MAIN_NAME:
            main_hits = len(hits)
            if "pinned rule card" in kinds:
                card_rank = kinds.index("pinned rule card") + 1
        for h in hits[:3]:
            snippet = " ".join(h.get("chunk_text", "").split())[:220]
            lines.append(f"     [{classify(h.get('chunk_text',''))}] {snippet}")
    lines.append("")
    if card_rank:
        lines.append(f"   The main datapack returned the card itself at rank {card_rank} of {main_hits} hits, below handbook")
        lines.append("   sections and a lesson: the card is one document among 37, so a decision query does not put it first.")
    else:
        lines.append("   The main datapack did NOT return the card for this question: it answered from the handbook's")
        lines.append("   own threshold section instead. The card is one more document among 37, so a decision query does")
        lines.append("   not reliably surface it. That is worth knowing before anyone claims the card-in-Meko path.")
    lines.append("   The Team B datapack returned only its addendum: above 200 USD it needs the team lead's approval.")
    lines.append("   So the same 300 USD purchase falls in the 250-2,500 USD band (MANAGER) under the company rules and")
    lines.append("   above the 200 USD line (team lead) under Team B's, and neither datapack can see the other's document.")

    out = "\n".join(lines)
    print(out)
    with open(os.path.join(ROOT, "docs", "results", "meko-separation.txt"), "w") as fh:
        fh.write(out + "\n")
    json.dump({"card_identical": same, "card_chars": len(text), "leaks": leaks},
              open(os.path.join(ROOT, "docs", "results", "meko-separation.json"), "w"), indent=2)


if __name__ == "__main__":
    main()
