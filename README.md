# Hindsight Agents (ContextCon entry, theme: Show Your Work)

Positioned as auditability first: the main contribution is a recorded, inspectable decision trace. Token savings are a secondary, measured result with the caveats below.

Three small AI agents (intake, policy, approver) decide how a synthetic purchase request must be approved. Every step is recorded
in a local decision trace, so a non-technical reader can follow a decision and a run can be re-executed from a recorded step.
Policy documents and lessons live in **Meko**. This is an experiment on synthetic data, not a deployed product.

* **A. Black box**: every step (what was looked up, which rules, what was decided, token cost) is written to a local JSONL trace.
  `python3 -m hindsight.blackbox why|replay|report`. `why` and `report` are offline: no API key, no model call.
* **B. Lesson exchange**: when an agent gets a training case wrong, a lesson is written to Meko memory, promoted to the datapack, and read by agents before acting.
* **C. Token report**: every number is the real `usageMetadata` of the Gemini call, planner calls included.

## Checks

`python3 -m unittest discover tests` runs 26 offline tests with no keys and no network. The same three
checks (tests, the traceability figures, and `blackbox check` over the shipped trace) run in CI on every
push: `.github/workflows/offline-checks.yml`.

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

## What the trace can answer
`python3 -m tools.traceability` reads the recorded trace with no model call and writes
[docs/results/traceability.md](docs/results/traceability.md): 293 of 295 decisions cite only rules that
were retrieved for that decision, one decision takes three steps to explain, and the plain-language
account runs about 1,400 characters. It is a length, not a reading time.

## What Meko did in this build
* **Indexed once, then searched instead of re-read.** The 36 documents (16 policy, 20 distractors) were uploaded to the datapack knowledge base once. The full-handbook baseline re-sends that corpus in both the policy and the approver prompt: about 23,500 tokens of context per decision, measured (11,691 and 11,813 input tokens on those two prompts, against 920 and 1,040 with only the rule card).
* **16 lessons written and promoted** through memory, then retrieved with `knowledgebase_search`.
* **A gap the trace revealed.** Promoted lessons were invisible to `context_search` because of its distance floor, so the first lesson runs retrieved nothing. Reading our own trace is how we found that. We switched to `knowledgebase_search` and re-ran those conditions as the v2 rows; the first-attempt rows stay in RESULTS.md marked INVALID.
* **Conversations mirror the steps** for two conditions (60 runs) with per-step messages and token usage. Partial, see below.
* **`track_token_usage`** records the usage of every call; every token figure in this repo is that recorded number.
* **Two datapacks, separate contexts.** The rule card is stored as a knowledge document, a second datapack holds a conflicting synthetic context, and the same decision question gets each context's own answer; see Context separation below.

## What the numbers say, and what they do not
* **No measurable difference at n=30** between the rule card alone and the rule card plus Meko retrieval: 28/30 vs 28/30, Wilson 95% intervals 79-98%, overlapping. Retrieval cost about 660 tokens per decision more.
* **Card vs full handbook:** a compact rule card, distilled once from the documents (12,137 tokens, one-off, not in the per-decision numbers), used about 9x fewer tokens than the full-handbook prompt (24,100 vs 2,547) and got one fewer case right (29/30 vs 28/30; one sample, one seed). We do not claim equal quality.
* **The one case the card loses is a malformed label:** AUTO_APPRO_VE instead of AUTO_APPROVE, with the reasoning correct. It is counted as wrong.
* **Meko retrieval alone** scored 12/30: chunks often missed the rule that decided the case.
* **Lessons made no measurable difference** after the retrieval fix: 28/30 with the card either way, 11/30 vs 12/30 without it. The mechanism works and is visible in the trace; at this size we have no evidence it raises accuracy.
* The "full handbook" baseline gives the whole handbook (16 policy documents plus 20 distractors) to the policy and approver prompts; the intake agent gets none.

## How Meko is used
Used: knowledge base (36 documents, `context_search`, `knowledgebase_search`), memory plus promotion (16 lessons), conversations with per-step messages and token usage (partial, see below), `track_token_usage`.
The black box reads a local JSONL trace, and the rule card is also a local file. Both are in the repo.

Two more Meko primitives are wired in and tested offline, and their recorded live runs are **pending**:
`artifacts` (the rule card stored content-addressed and read back byte for byte) and `checkpoint/resume`
(a run stopped after one step and finished from its Meko memory). The code is `hindsight/artifacts.py`
and `hindsight/checkpoint.py`; the live runs are `python3 -m tools.meko_artifact` and
`python3 -m tools.resume_demo`. Why they are pending is under "The datapack was rebuilt" below.

## Context separation, and the card inside Meko
* **The rule card is a Meko knowledge document now**, `pinned-rule-card.md` in the datapack, not only a local file. The text Meko returns for it is byte-identical to the local file (2,434 characters, one chunk).
* **A second datapack holds a different context** (`hindsight-team-b`, a synthetic Team B procurement addendum whose threshold deliberately contradicts the company card). Five questions were asked of both datapacks and each returned only its own documents: 0 cross-datapack hits. Asked the same decision question, the two datapacks give the two different answers their contexts imply.
* **What the card in Meko actually does.** Fetching the card from Meko and using that text instead of the local file gave 29/30 at 2,556 tokens per decision, against 28/30 at 2,547 for the local file. Same card text, so this is the same condition sampled again: the only case that moved is h-012, where the local-card run typed the label `AUTO_APPRO_VE`. That is not an accuracy gain, and we do not claim one. The card also comes back at rank 4 of 11 hits on a plain decision question, so it has to be fetched deliberately.
`python3 -m tools.meko_separation` prints the separation checks and `python3 -m tools.meko_card_run` reruns the card-fetch condition; the recorded outputs are [docs/results/meko-separation.txt](docs/results/meko-separation.txt) and [docs/RESULTS.md](docs/RESULTS.md).

## Trace integrity

Every line of `docs/results/trace-MEKO.jsonl` carries `prev` (the previous line's hash) and `h`, the SHA-256 of
`prev` plus that line's content, so the file is a hash chain from the first line to the last. `python3 -m
hindsight.blackbox check --trace docs/results/trace-MEKO.jsonl` verifies it and prints the head hash; `python3 -m
tools.chain_trace demo --trace docs/results/trace-MEKO.jsonl --out docs/results/trace-chain.txt` breaks a copy
three ways (an edited field, a deleted line, two swapped lines, plus an appended line with no chain) and shows the
verifier naming the line each time. The recorded output is [docs/results/trace-chain.txt](docs/results/trace-chain.txt),
and the head at the time of writing is in [docs/results/trace-head.txt](docs/results/trace-head.txt).

What that proves: the file you have is the file that was written, line for line, unless someone rebuilt the whole
chain. What it does not prove: that the run happened. Rebuilding the chain is possible because the recorder is not
a signing authority, and the head hash sits in this same repository. A real proof would need a signature with a key
we cannot mint, or the head published somewhere we do not control. We say that instead of calling the trace tamper proof.

## The datapack was rebuilt
The Meko datapack this entry was first built on (December 2026) became unreachable on 1 January 2027:
both stored API keys return 401 and the account they belonged to has no datapacks. The Meko side is
therefore rebuilt from this repository by `python3 -m tools.rebuild_datapack` — two datapacks, the 36
documents, the rule card as a knowledge document and as an artifact, the lessons, ten held-out decisions
on a hash-chained trace, and the separation checks. `docs/results/rebuild.json` holds what it produced,
including the date it was built; until that file exists, the artifact and resume paths above are code and
offline tests only, and this README does not claim a live run. The December numbers in `docs/RESULTS.md` are unaffected: they come from
the recorded trace in this repository, not from the datapack.

## What we would do with one more month
* **Retrieval quality, then multi-seed**: the open question is whether better retrieval beats the card, not whether the card beats stuffing.
* **A real decision log** instead of synthetic requests, to test whether the recorder is useful outside a purchase approval.
Not used today: Postgres-backed features (the datapack's SQL surface), Meko's portal-side WorkbenchLM.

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
`why` explains one decision from its trace in plain words. The example above (h-003, EUR 2,880, about USD 3,110) is a WRONG decision on purpose: the rule says DEPT_HEAD, the run answered MANAGER, and `why` ends with "Audit says: DEPT_HEAD (does NOT match)". `check` is a structural consistency check plus a hash-chain verification, and the chain is not a signature: it catches a missing, duplicated or reordered step, a final answer that differs from the approver step, a wrong correct flag, and a POL rule cited but never retrieved in that run. It reports 2 shipped runs (`train-t-008-644398` and `meko+lessons-v2-h-002-e9f1d2`) that cite POL-01 without retrieving it. On top of that, `check` verifies the hash chain over the trace (see Trace integrity below). `python3 -m hindsight.summarize` rebuilds docs/RESULTS.md only from a full run (needs `runs/`, see below). `report` writes the audit report (open `/tmp/report.html`; each step has a "Show the retrieved passages" section with the full text). Our own report is already in `docs/results/report.html`.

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
