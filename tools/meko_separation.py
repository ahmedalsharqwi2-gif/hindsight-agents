#!/usr/bin/env python3
"""Demonstrate context separation between two Meko datapacks, and store the rule
card as a knowledge document instead of a local file.

    export MEKO_API_KEY=...
    python3 -m tools.meko_separation

It does three things and prints what Meko returned for each:
  1. uploads docs/results/pinned_card.txt into the main datapack as a knowledge document
  2. creates (or reuses) a second datapack and uploads one document that only exists there
  3. searches both datapacks with the same two questions, and shows that neither
     datapack returns the other's documents

No model call and no experiment run: this is a capability check, not a measurement.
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

# One document that must never show up in the main datapack.
TEAM_B_DOC = """# Team B procurement addendum (synthetic)

POL-B01. Any purchase made by Team B above 200 USD needs the team lead's written approval,
whatever the company-wide threshold says. This addendum applies to Team B only.

POL-B02. Team B may not buy from vendors outside the approved list without a security review.
"""


def find_or_create(m: Meko, name: str, description: str = "") -> str:
    """REST listing and creation: the MCP datapack_list tool wants a chat conversation id."""
    listing = m.rest("GET", "/datapacks")
    for dp in listing.get("data", []):
        if dp.get("datapack_name") == name:
            return dp["datapack_id"]
    created = m.rest("POST", "/datapacks", {"name": name, "description": description})
    print(f"created datapack {name}: {json.dumps(created)[:300]}")
    listing = m.rest("GET", "/datapacks")
    for dp in listing.get("data", []):
        if dp.get("datapack_name") == name:
            return dp["datapack_id"]
    raise SystemExit(f"could not find or create datapack {name}")


def _datapacks(result) -> list[dict]:
    """Pull the datapack list out of an MCP tool result, whatever the wrapper looks like."""
    payload = result
    for _ in range(4):
        if isinstance(payload, dict) and "datapacks" in payload:
            return payload["datapacks"]
        if isinstance(payload, dict) and "content" in payload:
            payload = payload["content"]
            continue
        if isinstance(payload, dict) and "result" in payload:
            payload = payload["result"]
            continue
        if isinstance(payload, list) and payload and isinstance(payload[0], dict) and "text" in payload[0]:
            payload = json.loads(payload[0]["text"])
            continue
        break
    return []


def upload(m: Meko, datapack_id: str, filename: str, data: bytes) -> None:
    m.datapack_id = datapack_id
    doc = m.upload_knowledge(filename, data, "text/markdown")
    status = m.wait_indexed(doc.get("status_url") or doc.get("_status_url") or "")
    print(f"  uploaded {filename} -> {datapack_id}: {status}")


def search(m: Meko, datapack_id: str, query: str, conversation_id: str, limit: int = 8) -> list[dict]:
    res = m.call("knowledgebase_search", query=query, datapack_id=datapack_id, conversation_id=conversation_id, limit=limit)
    return res.get("results", []) if isinstance(res, dict) else []


def classify(chunk_text: str) -> str:
    if "POL-B01" in chunk_text:
        return "team-b addendum"
    if "POL-01: Purpose applies to all Northwind purchases" in chunk_text:
        return "pinned rule card"
    return "handbook document"


def main() -> None:
    m = Meko(api_key=os.environ["MEKO_API_KEY"], datapack_id=None)
    m.connect()
    main_id = find_or_create(m, MAIN_NAME, "Hindsight Agents: the 36-document handbook and lessons (ContextCon)")
    second_id = find_or_create(m, SECOND_NAME, "Second context for the separation demo: Team B's addendum only")
    print(f"main datapack {MAIN_NAME} = {main_id}")
    print(f"second datapack {SECOND_NAME} = {second_id}")

    print("uploading documents")
    with open(CARD, "rb") as fh:
        upload(m, main_id, "pinned-rule-card.md", fh.read())
    upload(m, second_id, "team-b-procurement-addendum.md", TEAM_B_DOC.encode())

    conv = m.call("conversation_create", title="hindsight separation demo", agent_id="hindsight-demo")
    conversation_id = conv.get("id") or conv.get("conversation_id")
    print(f"conversation for the searches: {conversation_id}")

    questions = [
        ("card question", "what are the approval thresholds in the rule card"),
        ("team B question", "who must approve a Team B purchase above 200 USD"),
    ]
    lines = []
    lines.append(f"main datapack {MAIN_NAME} = {main_id}")
    lines.append(f"second datapack {SECOND_NAME} = {second_id}")
    lines.append(f"conversation used for the searches = {conversation_id}")
    lines.append("")
    lines.append("documents uploaded")
    lines.append(f"  {MAIN_NAME}: pinned-rule-card.md ({os.path.getsize(CARD)} bytes, the card that was a local file)")
    lines.append(f"  {SECOND_NAME}: team-b-procurement-addendum.md ({len(TEAM_B_DOC)} bytes, exists only in this datapack)")
    lines.append("")
    lines.append("knowledgebase_search, same two questions against both datapacks")
    leaks = 0
    for label, q in questions:
        lines.append(f"  Q: {q}")
        for name, dp in ((MAIN_NAME, main_id), (SECOND_NAME, second_id)):
            hits = search(m, dp, q, conversation_id)
            kinds = [classify(h.get("chunk_text", "")) for h in hits]
            summary = ", ".join(kinds) or "nothing"
            lines.append(f"    {name:16s} {len(hits)} hit(s): {summary}")
            if name == MAIN_NAME and "team-b addendum" in kinds:
                leaks += 1
            if name == SECOND_NAME and "pinned rule card" in kinds:
                leaks += 1
    lines.append("")
    lines.append(f"separation: {leaks} cross-datapack leak(s). "
                 + ("Each datapack returned only its own documents." if leaks == 0 else "A document was visible from the wrong datapack."))
    out = "\n".join(lines)
    print(out)
    with open(os.path.join(ROOT, "docs", "results", "meko-separation.txt"), "w") as fh:
        fh.write(out + "\n")


if __name__ == "__main__":
    main()
