# Hindsight Agents (ContextCon entry)

Three small AI agents (intake, policy, approver) decide how a purchase request must be approved. Each decision is recorded
so a non-technical reader can see why, and replayed from any step. Context and lessons live in **Meko**.

* **A. Black box**: every step (what was looked up, what was understood, which rules, token cost) is recorded. `python -m hindsight.blackbox why|replay|report`.
* **B. Lesson exchange**: when an agent gets a case wrong, a lesson is written to Meko memory, promoted to the datapack, and read by other agents before acting.
* **C. Token report**: every number is the real `usageMetadata` of the Gemini call, planner calls included.

## Measured results
See [docs/RESULTS.md](docs/RESULTS.md) and the raw files in `docs/results/` (state, full trace, pinned card).
30 held-out cases, one seed, model `gemini-3.5-flash-lite` (free tier). Small n: a one-case gap is within noise.

What we found, including what did not work:
* Full handbook in every prompt is accurate but costs about 24k tokens per decision.
* Meko retrieval alone is about 14x cheaper but accuracy collapses (40%): retrieved chunks often miss the needed rule.
* Adding a **pinned rule card** (distilled once by the LLM from the documents; one-off cost not counted per decision) restores accuracy at about 3.2k tokens.
* **Lessons did not help in our measurement.** With lesson retrieval working (v2): Meko plus lessons 11/30 vs 12/30 without lessons; pinned card plus lessons 28/30, the same as pinned card alone. The generic lessons our agents wrote did not fix retrieval misses. The lesson exchange works mechanically (written, promoted, read by other agents, visible in the trace and replay), but we have no evidence it improves accuracy at this size.
* Our first lesson runs never surfaced a lesson: promoted lessons sit in the knowledge base and `context_search` hides them behind its distance floor. We found this by inspecting our own trace, fixed it (`knowledgebase_search`), and re-ran as the "v2" variants. Those earlier lesson numbers must not be read as a lesson effect.

## Honest disclosures
* **AI use**: this project was built with AI assistance (code, documents and the lessons are LLM-generated). The decisions are made by Gemini through a free API key. Ground truth is a deterministic rule engine in `scenario.py`.
* **Synthetic data**: the handbook, the 20 distractor policy docs (`docs/distractors/`), and all purchase requests are synthetic. Nothing here is real company data.
* Free tools only (Meko Free plan, Gemini free tier, GitHub).

## Run it
```
export MEKO_API_KEY=...            # your own Meko key
python -m hindsight.setup_datapack # creates the datapack from the handbook and distractors
export MEKO_DATAPACK_ID=...
python -m hindsight.experiment --train 24 --heldout 30
python -m hindsight.summarize
python -m hindsight.blackbox report --trace runs/trace-MEKO.jsonl --out runs/report.html
```
