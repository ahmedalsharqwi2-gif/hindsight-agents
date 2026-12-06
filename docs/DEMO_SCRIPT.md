# Demo video script (under 5 minutes, for Ahmed to narrate)

Numbers marked [FILL] come from docs/RESULTS.md after the final run. Do not say anything the results do not show.

**0:00 The problem (20s).** Agents make decisions nobody can explain, repeat each other's mistakes, and burn tokens re-reading everything. This entry attacks all three with Meko.
Screen: README title and the three bullets (A, B, C).

**0:20 The system (30s).** Three agents: intake reads a purchase request, policy finds the rules, approver decides. Policy documents (36, all synthetic) live in a Meko datapack.
Screen: Meko dashboard, datapack "hindsight" with 36 documents.

**0:50 Show your work (75s).** Open runs/report.html. Pick one decision. Read the plain-language account: what each agent looked up, which rules (POL-xx) it used, the cost in tokens, and whether the rule engine agrees. Then show a replay: same decision re-run from step 2 without the lesson, and what changed.
Screen: report.html, one correct card, one miss.

**2:05 Lesson exchange (60s).** A failed case produces a lesson, stored in Meko memory and promoted to the datapack. Another agent reads it before acting. Be upfront: our first run never surfaced the lessons (a retrieval-floor bug we found in our own trace), we fixed it and re-measured. State the v2 result as it is [FILL].
Screen: Meko dashboard memories or knowledge base showing LESSON entries; the trace line showing a lesson in context.

**3:05 Tokens (60s).** The table: full handbook 29/30 at about 24,100 tokens; Meko retrieval alone 12/30 at about 1,790; pinned rule card plus Meko 28 to 29 of 30 at about 3,200. About 7x fewer tokens at about the same accuracy. Say n=30, one seed, free model, card distilled once.
Screen: docs/RESULTS.md.

**4:05 Honesty and close (40s).** Built with AI help, synthetic data, free tools only, every number measured. Repo link and how to run it.
Screen: README disclosures.
