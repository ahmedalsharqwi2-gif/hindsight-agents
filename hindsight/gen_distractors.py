"""One-off: generate synthetic distractor policy documents (HR, IT, facilities...) so the handbook is a realistic size.
They deliberately say nothing about purchase approval. Output is committed to docs/distractors/ and disclosed."""
import os, sys
from .llm import LLM
TOPICS = ["Remote work and home office", "Parental and family leave", "Code of conduct", "Information security basics",
 "Password and device hygiene", "Onboarding and offboarding checklist", "Performance review cycle", "Workplace safety and first aid",
 "Visitor and badge policy", "Social media and press guidelines", "Meeting room booking etiquette", "Holiday calendar and time off",
 "Learning and development budget process", "Bring your own device", "Incident response runbook overview", "Data retention schedule",
 "Anti-harassment and reporting", "Internal tooling support hours", "Facilities and cleaning schedule", "Company events and volunteering"]
llm = LLM()
os.makedirs("docs/distractors", exist_ok=True)
for i, t in enumerate(TOPICS, 1):
    out, _ = llm.generate_json("You write realistic internal company policy documents as JSON {\"markdown\": str}.",
        f"Write a 300 to 380 word policy document titled '{t} (POL-D{i:02d})' for Northwind, a 200-person software company. "
        "Use headings and bullet points. It must NOT mention purchasing, buying, approvals of spend, vendors, budgets, currencies or invoice amounts.")
    open(f"docs/distractors/D{i:02d}-{t.lower().replace(' ','-')}.md", "w").write(out["markdown"].strip() + "\n")
    print(i, t, len(out["markdown"].split()), flush=True)
