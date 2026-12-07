# Hindsight Agents (ContextCon entry)

Three small AI agents (intake, policy, approver) decide how a purchase request must be approved. Each decision is recorded
so a non-technical reader can see why, and replayed from any step. Context and lessons live in **Meko**.

* **A. Black box**: every step (what was looked up, what was understood, which rules, token cost) is recorded. `python -m hindsight.blackbox why|replay|report`.
* **B. Lesson exchange**: when an agent gets a case wrong, a lesson is written to Meko memory, promoted to the datapack, and read by other agents before acting.
* **C. Token report**: every number is the real `usageMetadata` of the Gemini call, planner calls included.

## Demo video
[demo/hindsight-demo.mp4](demo/hindsight-demo.mp4) (2 min). The voiceover is a synthetic text-to-speech voice (Microsoft Edge neural voice via the free `edge-tts` package); the script is in `demo/voiceover-script.json`.

## Measured results
See [docs/RESULTS.md](docs/RESULTS.md) and the raw files in `docs/results/` (state, full trace, pinned card).
30 held-out cases, one seed, model `gemini-3.5-flash-lite` (free tier). Small n: a one-case gap is within noise.

What we found, including what did not work:
* Full handbook in every prompt is accurate but costs about 24k tokens per decision.
* Meko retrieval alone is about 14x cheaper but accuracy collapses (40%): retrieved chunks often miss the needed rule.
* Adding a **pinned rule card** (distilled once by the LLM from the documents; one-off cost not counted per decision) restores accuracy at about 3.2k tokens.
* **Lessons did not help in our measurement.** With lesson retrieval working (v2): Meko plus lessons 11/30 vs 12/30 without lessons; pinned card plus lessons 28/30, the same as pinned card alone. The generic lessons our agents wrote did not fix retrieval misses. The lesson exchange works mechanically (written, promoted, read by other agents, visible in the trace and replay), but we have no evidence it improves accuracy at this size.
* Our first lesson runs never surfaced a lesson: promoted lessons sit in the knowledge base and `context_search` hides them behind its distance floor. We found this by inspecting our own trace, fixed it (`knowledgebase_search`), and re-ran as the "v2" variants. Those earlier lesson numbers must not be read as a lesson effect.

## Meko usage and a note on traces
Knowledge base (36 docs), `context_search` and `knowledgebase_search`, memory plus promotion (16 lessons), conversations with per-step messages and token usage, and the local JSONL decision trace that the black box reads.
Honest note: our first runs sent step messages under the wrong `agent_id`, Meko returned an error object, and our client did not treat it as an error, so the Meko Conversations view was empty. We fixed the client (errors now raise) and re-sent the recorded steps for two conditions (full-context and pinned+lessons-v2, 60 runs) with `hindsight/backfill_meko.py`. The other conditions are in the local trace only. The measured numbers do not depend on this.

## Honest disclosures
* **AI use**: this project was built with AI assistance (code, documents and the lessons are LLM-generated). The decisions are made by Gemini through a free API key. Ground truth is a deterministic rule engine in `scenario.py`.
* **Synthetic data**: the handbook, the 20 distractor policy docs (`docs/distractors/`), and all purchase requests are synthetic. Nothing here is real company data.
* Free tools only (Meko Free plan, Gemini free tier, GitHub).

## Run it
Needs Python 3.10+ and nothing else (standard library only). Free accounts: Meko (https://cloud.mekodata.ai) and Google AI Studio.
```
git clone <this repo> && cd hindsight-agents
export GEMINI_API_KEYS=key1,key2   # free Gemini keys; the free tier is 500 requests per day per key
export MEKO_API_KEY=...            # Meko Settings > API keys
# In the Meko dashboard create an empty datapack and copy its id (Datapacks > your pack > ID)
export MEKO_DATAPACK_ID=<datapack id>
python3 -m hindsight.setup_datapack   # uploads the 36 handbook + distractor documents and waits for indexing
export HINDSIGHT_OUT=runs
python3 -m hindsight.experiment --train 24 --heldout 30   # resumable: rerun to continue after a time limit or quota stop
python3 -m hindsight.summarize                            # writes docs/RESULTS.md
python3 -m hindsight.blackbox report --trace runs/trace-MEKO.jsonl --out runs/report.html --condition meko+pinned+lessons-v2
python3 -m hindsight.blackbox why <run_id> --trace runs/trace-MEKO.jsonl
```
`HINDSIGHT_BUDGET_S` limits how long each experiment call runs. The full run is about 1,000 Gemini calls, so on the free tier it takes more than one day with a single key.
Our own run's trace and report are in `docs/results/`, so you can read the audit report without running anything.
