# Submission text — DRAFT for Ahmed's approval

Status: draft, 1 January 2027. Not submitted anywhere. Lines marked **[PENDING]** wait on the recorded
Meko runs (`tools/meko_artifact`, `tools/resume_demo`); nothing is claimed there before it is recorded.
Written for the HackerEarth submission fields, in order.

---

## Project name

Hindsight Agents

## One line

A decision flight recorder for a three-agent purchase approval: every step is written to a hash-chained
trace, the rules and lessons live in Meko, and anyone can explain one decision in two minutes.

## Challenge

Challenge 7 — Show Your Work (Best auditability).

## The problem

When agents approve, route or reject, the hard question is why. Logs show what happened, not what the
agent read, which rule it applied, or what it cost. In a multi-agent run the account usually breaks
between agents. A judge, an auditor or the person who has to explain the decision the next morning
needs the reasoning, the retrieved context and the memory that shaped it, in one place they can follow.

## What it does

Three agents (intake, policy, approver) decide how a synthetic purchase request must be approved.
Every step records the query, the retrieved context with its source, the prompt, the output and the
real token usage. From that file, with no model call and no key:

* `blackbox why <run>` explains one decision in plain words: what each agent read, which rules it
  applied, the effective amount, the label, and whether the audit agrees.
* `blackbox report` writes an audit report where each step opens its retrieved passages.
* `blackbox check` verifies the structure and the hash chain: a missing step, a reordered pair, an
  edited field or a cited rule that was never retrieved is reported by line.

## How Meko is used

| Meko feature | In this build |
|---|---|
| Knowledge base | 36 documents (16 policy, 20 distractors) indexed once and searched, not re-read into every prompt |
| Memory + promotion | 16 lessons written by the agents after a wrong training case, promoted to the datapack, read before acting |
| Conversations | the steps of two conditions mirrored as conversations with per-step messages |
| `track_token_usage` | every token figure in the repo is the number Meko recorded |
| Datapacks | a second datapack with a conflicting procurement context; the same question gets each context's own answer, zero cross-datapack hits |
| Artifacts | the rule card stored as an artifact, read back byte for byte, and unreadable from a second datapack **[PENDING]** |
| Trace and resume | a run stopped after one step and finished from its Meko checkpoint, the finished step restored rather than re-derived **[PENDING]** |

The card is also a knowledge document, and the text Meko returns is byte-identical to the local file
(2,434 characters, one chunk). Fetching it from Meko instead of the local file gave 29/30 at 2,556
tokens against 28/30 at 2,547: the same condition sampled again, not a gain.

## What we measured

Thirty held-out cases per condition, one seed, one free model, token counts from the real usage
metadata. Full table and caveats in `docs/RESULTS.md`.

| Variant | Correct | Mean tokens per decision |
|---|---|---|
| Full handbook in the prompt, no Meko | 29/30 | about 24,100 |
| Meko retrieval only | 12/30 | about 1,790 |
| Pinned rule card + Meko retrieval | 28/30 | about 3,210 |
| Pinned rule card only (ablation) | 28/30 | about 2,550 |

The claim is not accuracy. The claim is that a compact card cut the context re-sent per decision about
nine times (24,100 to 2,550), and that the trace answers the question the challenge asks: across the
295 recorded decisions, 293 cite only rules that were retrieved for that decision, a decision takes
three steps to explain, and the plain-language account is about 1,400 characters.

## What we do not claim

* No accuracy gain from Meko. At n=30 the card alone and the card with Meko retrieval both score 28/30,
  with overlapping intervals, and retrieval costs about 660 tokens a decision.
* Lessons made no measurable difference after the retrieval fix (28/30 either way).
* The chain is not a signature. It shows the file was not edited line by line; it cannot prove the run
  happened, because the recorder is not a signing authority and the head hash sits in this repository.
* Replay is local re-execution, not a Meko resume **[PENDING: replaced by the recorded resume]**.
* Synthetic company, synthetic handbook, synthetic requests. Lessons are written after the model has
  seen the correct label, which a real deployment would not do.

## Reproduce it in five minutes, no keys

```
git clone https://github.com/ahmedalsharqwi2-gif/hindsight-agents && cd hindsight-agents
python3 -m unittest discover tests
python3 -m hindsight.blackbox why meko+pinned+lessons-v2-h-003-e1cd6c --trace docs/results/trace-MEKO.jsonl
python3 -m hindsight.blackbox check --trace docs/results/trace-MEKO.jsonl
python3 -m tools.traceability
```

The full run needs a free Meko account and free Google AI Studio keys; the steps are in the README.

## Links

* Repository: https://github.com/ahmedalsharqwi2-gif/hindsight-agents (MIT)
* Demo video: **[PENDING: new two-minute cut]**
* Deck: `docs/slides/Hindsight-Agents-deck.pdf`

## Disclosures

Built with AI assistance (code, documents and lessons are LLM-generated; decisions are the model's,
ground truth is a deterministic rule engine). Synthetic voiceover. Synthetic data throughout. Free
tools only: Meko Free/Standard plan, Gemini free tier, GitHub. MIT licence.
