# Hindsight Agents (ContextCon entry, theme: Show Your Work)

Positioned as auditability first: the main contribution is a recorded, inspectable decision trace. Token savings are a secondary, measured result with the caveats below.

Three small AI agents (intake, policy, approver) decide how a synthetic purchase request must be approved. Every step is recorded
in a local decision trace, so a non-technical reader can follow a decision and a run can be re-executed from a recorded step.
Policy documents and lessons live in **Meko**. This is an experiment on synthetic data, not a deployed product.

* **A. Black box**: every step (what was looked up, which rules, what was decided, token cost) is written to a local JSONL trace.
  `python3 -m hindsight.blackbox why|replay|report`. `why` and `report` are offline: no API key, no model call.
* **B. Lesson exchange**: when an agent gets a training case wrong, a lesson is written to Meko memory, promoted to the datapack, and read by agents before acting.
* **C. Token report**: every number is the real `usageMetadata` of the Gemini call, planner calls included.

## Demo video
[Watch it with a player](https://ahmedalsharqwi2-gif.github.io/hindsight-agents/docs/demo.html) or open [demo/hindsight-demo.mp4](demo/hindsight-demo.mp4) directly (about 2 min). The voiceover is a synthetic text-to-speech voice (Microsoft Edge neural voice via the free `edge-tts` package); the script is in `demo/voiceover-script.json`.

## Measured results (30 held-out cases, one seed, `gemini-3.5-flash-lite`, free tier)
Full table with intervals and notes: [docs/RESULTS.md](docs/RESULTS.md). Raw files: `docs/results/`.

| Variant | Correct | Mean tokens / decision |
|---|---|---|
| Full handbook in the policy and approver prompts, no Meko | 29/30 | about 24,100 |
| Meko retrieval only | 12/30 | about 1,790 |
| Pinned rule card + Meko retrieval | 28/30 | about 3,210 |
| **Pinned rule card only, no Meko retrieval** (ablation) | 28/30 | about 2,550 |

What this shows, and what it does not:
* A compact rule card, distilled once from the documents (12,137 tokens, one-off, not in the per-decision numbers), used about 9x fewer tokens than the full-handbook prompt (24,100 vs 2,550) and got one fewer case right (28 vs 29, one sample, one seed). We do not claim equal quality.
* **Meko retrieval did not help on top of the card in this experiment**: the card alone got the same 28/30 and cost about 660 tokens less. Meko retrieval alone failed (12/30): chunks often missed the needed rule.
* **Lessons did not help**: 11/30 vs 12/30 without the card and 28/30 vs 28/30 with it. The generic lessons our agents wrote did not fix retrieval misses. The mechanism works (written, promoted, read, visible in the trace) but we have no evidence it raises accuracy at this size.
* Our first lesson runs never surfaced a lesson (promoted lessons sit in the knowledge base and `context_search` hides them behind its distance floor). We found this by reading our own trace, fixed it with `knowledgebase_search` and re-ran as the "v2" variants. The first-attempt rows in RESULTS.md are labelled INVALID.
* The "full handbook" baseline gives the whole handbook (16 policy documents plus 20 distractors) to the policy and approver prompts; the intake agent gets none.

## How Meko is used, and how it is not
Used: knowledge base (36 documents, `context_search`, `knowledgebase_search`), memory plus promotion (16 lessons), conversations with per-step messages and token usage (partial, see below), `track_token_usage`.
Not used: artifacts, Postgres-backed features, Meko's trace-and-resume. The black box reads a **local** JSONL trace, and the rule card is a local file, not stored in Meko. Our measurements show the knowledge-base retrieval did not add accuracy over the local card.

### Trace and conversations: what is and is not in Meko
* The complete record of every condition is the local trace `docs/results/trace-MEKO.jsonl`.
* Our first runs sent step messages under the wrong `agent_id`, Meko returned an error object, and our client did not treat it as an error, so the Meko Conversations view was empty. We fixed the client (errors now raise) and re-sent the recorded steps for two conditions (full-context and pinned+lessons-v2, 60 runs) with `hindsight/backfill_meko.py`. The first 25 pinned-only runs were written live. The Meko free tier then hit its lifetime limit of 1,000 `conversation_add_message` calls, so the last 5 pinned-only runs and all other conditions are local only.
* The Meko copies are a lossy mirror: the stored input is the first 1,500 characters of the prompt, at most 4 context ids are kept, the role is in metadata (one `pipeline` agent id, not one id per agent), and backfilled messages carry the backfill time, not the original execution time.
* The measured numbers do not depend on the Meko conversations.

## Replay is local re-execution
`blackbox replay` re-runs the agents from a recorded step, using the recorded earlier outputs and recorded context, and makes a new model call (new tokens, new sample). It does not query Meko again and does not resume a Meko conversation. One replay is one sample of a stochastic model and is not proof of what caused the original answer.
`python3 -m hindsight.blackbox report --live-replay` adds such a without-lessons replay to the report; the default report does not.

## Honest disclosures
* **AI use**: built with AI assistance (code, documents and the lessons are LLM-generated). Decisions are made by Gemini through a free API key. Ground truth is a deterministic rule engine in `scenario.py`.
* **Synthetic data**: the handbook, the 20 distractor documents (`docs/distractors/`) and all requests are synthetic. Lessons were written after the model was shown the correct label and audit reason (oracle feedback), which a real deployment would not have.
* **Voiceover**: synthetic text-to-speech.
* Free tools only (Meko Free plan, Gemini free tier, GitHub). MIT licence.

## Quick look, no keys, 5 minutes
```
git clone https://github.com/ahmedalsharqwi2-gif/hindsight-agents && cd hindsight-agents
python3 -m unittest discover tests                                    # offline smoke test
python3 -m hindsight.blackbox why meko+pinned+lessons-v2-h-003-e1cd6c --trace docs/results/trace-MEKO.jsonl
python3 -m hindsight.blackbox report --trace docs/results/trace-MEKO.jsonl --out /tmp/report.html --condition meko+pinned+lessons-v2
python3 -m hindsight.blackbox check --trace docs/results/trace-MEKO.jsonl   # structural check of all 265 recorded runs; reports 2 known runs, add --strict for exit code 1
```
`why` explains one decision from its trace in plain words. The example above (h-003, EUR 2,880, about USD 3,110) is a WRONG decision on purpose: the rule says DEPT_HEAD, the run answered MANAGER, and `why` ends with "Audit says: DEPT_HEAD (does NOT match)". `check` is a structural consistency check, not a signature: it catches a missing, duplicated or reordered step, a final answer that differs from the approver step, a wrong correct flag, and a POL rule cited but never retrieved in that run. It reports 2 shipped runs (`train-t-008-644398` and `meko+lessons-v2-h-002-e9f1d2`) that cite POL-01 without retrieving it; the trace has no hash chain, so it cannot prove nobody edited the file. `python3 -m hindsight.summarize` rebuilds docs/RESULTS.md only from a full run (needs `runs/`, see below). `report` writes the audit report (open `/tmp/report.html`; each step has a "Show the retrieved passages" section with the full text). Our own report is already in `docs/results/report.html`.

## Full run (about 1,000 Gemini calls; more than a day on one free key)
Needs Python 3.10+ (standard library only), a free Meko account and free Google AI Studio keys.
```
export GEMINI_API_KEYS=key1,key2   # free tier: 500 requests per day per key
export MEKO_API_KEY=...            # Meko Settings > API keys
# In the Meko dashboard create an empty datapack and copy its id
export MEKO_DATAPACK_ID=<datapack id>
python3 -m hindsight.setup_datapack
export HINDSIGHT_OUT=runs
python3 -m hindsight.experiment --train 24 --heldout 30   # resumable: rerun until it prints the summary
python3 -m hindsight.pinned_only                           # ablation: card without Meko retrieval
python3 -m hindsight.summarize                             # writes docs/RESULTS.md
python3 -m hindsight.blackbox report --trace runs/trace-MEKO.jsonl --out runs/report.html --condition meko+pinned+lessons-v2
python3 -m hindsight.blackbox replay <run_id> --from 1 --without-lessons --trace runs/trace-MEKO.jsonl   # live model call
```
`HINDSIGHT_BUDGET_S` limits how long each experiment call runs. Note: the Meko free tier caps `conversation_add_message` at 1,000 calls for the account's lifetime, which one full run uses up; set `MIRROR=0` for `pinned_only` to skip the Meko mirror.
