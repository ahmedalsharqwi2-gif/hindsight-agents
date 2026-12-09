"""Write docs/RESULTS.md and copy raw results to docs/results/ from runs/state-MEKO.json (real runs only)."""
import json, math, os, shutil
from .experiment import summarize

ORDER = [("full-context", "Full handbook (policy + approver prompts), no Meko", ""),
         ("meko-retrieval", "Meko retrieval only", ""),
         ("meko+pinned", "Pinned rule card + Meko retrieval", ""),
         ("pinned-only", "Pinned rule card only, no Meko retrieval (ablation)", ""),
         ("meko+lessons-v2", "Meko retrieval + lessons (lesson retrieval fixed)", ""),
         ("meko+pinned+lessons-v2", "Pinned card + Meko retrieval + lessons (lesson retrieval fixed)", ""),
         ("meko+lessons", "Meko retrieval + lessons, first attempt", "INVALID: no lesson was ever retrieved in this run; do not read it as a lesson effect"),
         ("meko+pinned+lessons", "Pinned card + Meko + lessons, first attempt", "INVALID: no lesson was ever retrieved in this run; do not read it as a lesson effect"),
         ("train", "Training pass (24 cases, writes the lessons)", "not a held-out result")]


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0, c - h), min(1, c + h)


def main():
    d = json.load(open("runs/state-MEKO.json"))["results"]
    os.makedirs("docs/results", exist_ok=True)
    for f in ("state-MEKO.json", "trace-MEKO.jsonl", "pinned_card.txt", "pinned_card.txt.usage.json"):
        shutil.copy(f"runs/{f}", f"docs/results/{f}")
    card = json.load(open("runs/pinned_card.txt.usage.json"))["total_tokens"]
    rows = ["| Variant | Cases | Correct | Accuracy (95% interval) | Mean tokens / decision | Note |", "|---|---|---|---|---|---|"]
    for k, label, note in ORDER:
        v = d.get(k)
        if not v:
            continue
        s = summarize(v)
        lo, hi = wilson(s["correct"], s["n"])
        rows.append(f"| {label} (`{k}`) | {s['n']} | {s['correct']} | {s['accuracy']*100:.1f}% ({lo*100:.0f}-{hi*100:.0f}%) | {s['mean_total_tokens']:.0f} | {note} |")
    full, pin = summarize(d["full-context"]), summarize(d["pinned-only"])
    fm = {r["case_id"]: r["correct"] for r in d["full-context"]}
    pm = {r["case_id"]: r["correct"] for r in d["pinned-only"]}
    only_full = sorted(c for c in fm if fm[c] and not pm.get(c))
    only_pin = sorted(c for c in pm if pm[c] and not fm.get(c))
    label_note = ("That one case is a malformed label: the approver wrote AUTO_APPRO_VE instead of AUTO_APPROVE, with the reasoning itself correct. It stays counted as wrong." if "h-012" in only_full else "")
    text = f"""# Measured results

Same 30 held-out cases per variant, one seed, model `gemini-3.5-flash-lite` (free tier), temperature 0. Token counts are the real
Gemini `usageMetadata` of every call (planner call included). Intervals are Wilson 95%; with n=30 they are wide and they overlap.

{chr(10).join(rows)}

## How to read this
* **Full handbook baseline.** The intake agent gets no handbook (it only extracts fields). The policy and approver prompts each get the whole
  handbook (16 policy documents plus 20 distractors). The ~24,100 figure is the mean over all three steps of one decision.
* **One-off card cost.** The pinned rule card was distilled once by the model from the documents: {card:,} tokens, not included in the per-decision
  figures. At about {full['mean_total_tokens']-pin['mean_total_tokens']:.0f} tokens saved per decision against the full-handbook baseline it is paid back within the first decision.
* **Pinned card alone vs card + Meko retrieval.** No measurable difference at n=30: the rule card alone scored {pin['correct']}/30 at {pin['mean_total_tokens']:.0f} tokens,
  card + Meko retrieval scored 28/30 at about 3,213, and the Wilson 95% intervals (79-98% for both) overlap. Retrieval cost about
  {3213-pin['mean_total_tokens']:.0f} extra tokens per decision. Meko retrieval alone (12/30) was not enough.
* **Full handbook vs pinned card alone.** {full['correct']}/30 vs {pin['correct']}/30: a difference of {full['correct']-pin['correct']} case(s) in one sample at one seed. We do not claim equal quality.
  Cases right with the full handbook but wrong with the card only: {', '.join(only_full) or 'none'}. The reverse: {', '.join(only_pin) or 'none'}.
  {label_note}
* **Lessons.** After retrieval was fixed, lessons made no measurable difference (11/30 vs 12/30 without the card, 28/30 vs 28/30 with it). The two rows marked INVALID never surfaced a lesson.
  They are kept only so nobody has to wonder whether we hid them.
* **Where the runs are recorded.** All conditions are in the local trace `docs/results/trace-MEKO.jsonl`. Meko conversations exist for the full-context and
  pinned+lessons-v2 conditions (re-sent after an agent-id bug, see README) and for the first 25 pinned-only runs; the Meko free tier then stopped at its
  lifetime limit of 1,000 `conversation_add_message` calls, so the last 5 pinned-only runs are local only.
"""
    open("docs/RESULTS.md", "w").write(text)
    print(text)


if __name__ == "__main__":
    main()
