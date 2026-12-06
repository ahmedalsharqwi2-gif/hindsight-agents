"""Write docs/RESULTS.md and copy raw results to docs/results/ from runs/state-MEKO.json (real runs only)."""
import json, os, shutil
from .experiment import summarize
d = json.load(open("runs/state-MEKO.json"))["results"]
os.makedirs("docs/results", exist_ok=True)
for f in ("state-MEKO.json", "trace-MEKO.jsonl", "pinned_card.txt", "pinned_card.txt.usage.json"):
    shutil.copy(f"runs/{f}", f"docs/results/{f}")
rows = ["| Variant | Cases | Correct | Accuracy | Mean tokens / decision |", "|---|---|---|---|---|"]
for k, v in d.items():
    if not v: continue
    s = summarize(v)
    rows.append(f"| {k} | {s['n']} | {s['correct']} | {s['accuracy']*100:.1f}% | {s['mean_total_tokens']:.0f} |")
open("docs/RESULTS.md", "w").write("# Measured results\n\nSame 30 held-out cases per variant (`train` is the 24-case training pass). Real Gemini `usageMetadata` token counts, planner call included.\n\n" + "\n".join(rows) + "\n")
print("\n".join(rows))
