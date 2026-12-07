# Demo video script (under 5 minutes, for Ahmed to narrate)

Numbers come from docs/RESULTS.md (final run done). Do say anything the results do not show.

**0:00 The problem (20s).** Agents make decisions nobody can explain, repeat each other's mistakes, and burn tokens re-reading everything. This entry attacks all three with Meko.
Screen: README title and the three bullets (A, B, C).

**0:20 The system (30s).** Three agents: intake reads a purchase request, policy finds the rules, approver decides. Policy documents (36, all synthetic) live in a Meko datapack.
Screen: Meko dashboard, datapack "hindsight" with 36 documents.

**0:50 Show your work (75s).** Open runs/report.html. Pick one decision. Read the plain-language account: what each agent looked up, which rules (POL-xx) it used, the cost in tokens, and whether the rule engine agrees. Then show a replay: same decision re-run from step 2 without the lesson, and what changed.
Screen: report.html, one correct card, one miss.

**2:05 Lesson exchange, the honest story (60s).** A failed case produces a lesson, stored in Meko memory and promoted to the datapack. Other agents read it before acting (show the yellow lesson boxes in the report). Say plainly: our first run never surfaced the lessons, a retrieval-floor bug we found by reading our own trace. After the fix, lessons did not raise accuracy (pinned card 28/30 with and without). Show decision h-003: the agent read a generic "emergency override" lesson and answered MANAGER; the replay without the lesson gives the correct DEPT_HEAD. The black box caught a lesson that hurt. That is why you record everything.
Screen: report.html, h-003 card with the replay box; Meko dashboard, 16 memories all promoted.

**3:05 Tokens (60s).** The table: full handbook 29/30 at about 24,100 tokens; Meko retrieval alone 12/30 at about 1,790; pinned rule card plus Meko 28 of 30 at about 3,200 to 3,400. About 7x fewer tokens at about the same accuracy. Say n=30, one seed, free model, card distilled once.
Screen: docs/RESULTS.md.

**4:05 Honesty and close (40s).** Built with AI help, synthetic data, free tools only, every number measured. Repo link and how to run it.
Screen: README disclosures.
