# Hindsight: design

Hindsight is a small, real multi-agent system (purchase approvals at a fictional company) wrapped in three things
that Meko makes possible:

A. **Black box.** Every step of every agent is recorded as a Meko conversation (inputs, retrieved context with
   sources and scores, output, token cost). `blackbox why` explains a decision in plain words. `blackbox replay`
   re-runs the agents from any step, with or without a lesson, so you can see what changed the outcome.
B. **Lesson exchange.** When the audit shows an agent was wrong, that agent writes a short general lesson into Meko
   memory (`memory_add`), promoted to shared knowledge (`memory_promote`). Other agents find it with
   `context_search` before they act. Measured by an A/B run on the same held-out requests.
C. **Token report.** Real token counts from the model (usage metadata) for three conditions: full handbook in the
   prompt, Meko retrieval only, Meko retrieval plus lessons. Also written to Meko with `track_token_usage`.

## Pipeline
intake (free text -> fields) -> policy (rules, effective USD, proposed label) -> approver (final label + plain reason).
Labels: AUTO_APPROVE, MANAGER, DEPT_HEAD, CFO, SECURITY_REVIEW, REJECT.

## Ground truth
A deterministic rule engine (`scenario.py`) implements the handbook. It is the "audit". The agents never see it.
Requests are generated with seeded randomness and traps: currency conversion, monthly prices (x12), repeat orders
inside 30 days, inclusive threshold edges, unapproved software vendors, 6-hour business class edge, outages.

## Experiment
1. Held-out requests through `full-context` and `meko-retrieval` (no lessons exist yet).
2. Training requests through the pipeline with audit feedback; failing agents write lessons (max 2 per failure type).
3. Same held-out requests through `meko+lessons`.
We report accuracy and mean tokens per decision with counts, not just percentages. Small samples are small samples.

## Honest limits
- The company, handbook and requests are synthetic. Distractor policy documents are synthetic too.
- The model is a free Gemini model; it may already do well without lessons. We report whatever we measure.
- Lessons are model-written. We cap them and show them verbatim.
- AI assistance: this project was built by an AI agent working for the entrant, who reviewed it. The video narration
  is by the entrant (rules of the contest permitting).
