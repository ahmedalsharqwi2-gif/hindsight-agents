# Measured results

Same 30 held-out cases per variant, one seed, model `gemini-3.5-flash-lite` (free tier), temperature 0. Token counts are the real
Gemini `usageMetadata` of every call (planner call included). Intervals are Wilson 95%; with n=30 they are wide and they overlap.

| Variant | Cases | Correct | Accuracy (95% interval) | Mean tokens / decision | Note |
|---|---|---|---|---|---|
| Full handbook (policy + approver prompts), no Meko (`full-context`) | 30 | 29 | 96.7% (83-99%) | 24100 |  |
| Meko retrieval only (`meko-retrieval`) | 30 | 12 | 40.0% (25-58%) | 1787 |  |
| Pinned rule card + Meko retrieval (`meko+pinned`) | 30 | 28 | 93.3% (79-98%) | 3213 |  |
| Pinned rule card only, no Meko retrieval (ablation) (`pinned-only`) | 30 | 28 | 93.3% (79-98%) | 2547 |  |
| Pinned rule card fetched from Meko as a knowledge document (`meko-card-fetch`) | 30 | 29 | 96.7% (83-99%) | 2556 | same card text, fetched with `knowledgebase_search` |
| Meko retrieval + lessons (lesson retrieval fixed) (`meko+lessons-v2`) | 30 | 11 | 36.7% (22-54%) | 1941 |  |
| Pinned card + Meko retrieval + lessons (lesson retrieval fixed) (`meko+pinned+lessons-v2`) | 30 | 28 | 93.3% (79-98%) | 3397 |  |
| Meko retrieval + lessons, first attempt (`meko+lessons`) | 30 | 16 | 53.3% (36-70%) | 1717 | INVALID: no lesson was ever retrieved in this run; do not read it as a lesson effect |
| Pinned card + Meko + lessons, first attempt (`meko+pinned+lessons`) | 30 | 29 | 96.7% (83-99%) | 3258 | INVALID: no lesson was ever retrieved in this run; do not read it as a lesson effect |
| Training pass (24 cases, writes the lessons) (`train`) | 24 | 14 | 58.3% (39-76%) | 1643 | not a held-out result |

## What the trace can answer (not an accuracy claim)

Accuracy is not where this build wins, so the entry also measures the thing it does claim: that a
decision can be followed. `python3 -m tools.traceability` computes three figures per condition from
the recorded trace, with no model calls, and writes [traceability.md](traceability.md):

* **Cited rules all traceable** — every rule the agents cited was in the context retrieved for that
  decision. 293 of 295 decisions pass. The two that do not are the runs `blackbox check` already
  names (POL-01 cited, never retrieved); they stay in the table. The `full-context` row is traceable
  by construction because the whole handbook is in its prompt, so read it separately.
* **Median steps to explain one decision** — 3, for every condition: intake, policy, approver.
* **Median characters to explain one decision** — about 1,400 for the card and retrieval conditions,
  the plain-language `why` account a judge reads in the two minutes the challenge asks about. It is
  a length, not a reading time, and not a user study.

## How to read this
* **Full handbook baseline.** The intake agent gets no handbook (it only extracts fields). The policy and approver prompts each get the whole
  handbook (16 policy documents plus 20 distractors). The ~24,100 figure is the mean over all three steps of one decision.
* **One-off card cost.** The pinned rule card was distilled once by the model from the documents: 12,137 tokens, not included in the per-decision
  figures. At about 21553 tokens saved per decision against the full-handbook baseline it is paid back within the first decision.
* **Pinned card alone vs card + Meko retrieval.** No measurable difference at n=30: the rule card alone scored 28/30 at 2,547 tokens, card + Meko retrieval scored 28/30 at about 3,213, and the Wilson 95% intervals (79-98% for both) overlap. Retrieval cost about 666 extra tokens per decision. Meko retrieval alone (12/30) was not enough.
* **Full handbook vs pinned card alone.** 29/30 vs 28/30: a difference of 1 case(s) in one sample at one seed. We do not claim equal quality.
  Cases right with the full handbook but wrong with the card only: h-012. The reverse: none. That one case is a malformed label: the approver wrote AUTO_APPRO_VE instead of AUTO_APPROVE, with the reasoning itself correct. It stays counted as wrong.
* **Card stored in Meko vs card in the prompt.** The rule card is also a Meko knowledge document now
  (`pinned-rule-card.md`, 2,434 characters, one chunk). A variant fetched that document with `knowledgebase_search` and used the
  returned text instead of the local file: 29/30 at 2,556 tokens per decision, against 28/30 at 2,547 for the local file. The card
  text Meko returns is byte-identical to the local file, so this is the same condition sampled again, not a new capability. The one
  case that moved is h-012, the malformed-label case: the local-card run typed `AUTO_APPRO_VE`, the Meko-fetch run typed `AUTO_APPROVE`.
  Read it as no difference. Meko does not buy accuracy here; it buys the card living in the same store as the rest of the context.
* **Where the card sits in retrieval.** Asked a decision question (`a 300 USD software purchase from an approved vendor, who must
  approve it`), the main datapack returned the card at rank 4 of 11 hits, behind handbook sections and a lesson. So the card-in-Meko
  path only works when it is fetched deliberately, which is what `meko-card-fetch` does; it is not something a plain decision query
  will find for you. `python3 -m tools.meko_separation` prints that search result.
* **Lessons.** After retrieval was fixed, lessons made no measurable difference (11/30 vs 12/30 without the card, 28/30 vs 28/30 with it). The two rows marked INVALID never surfaced a lesson.
  They are kept only so nobody has to wonder whether we hid them.
* **Where the runs are recorded.** All conditions are in the local trace `docs/results/trace-MEKO.jsonl`. Meko conversations exist for the full-context and
  pinned+lessons-v2 conditions (re-sent after an agent-id bug, see README) and for the first 25 pinned-only runs; the Meko free tier then stopped at its
  lifetime limit of 1,000 `conversation_add_message` calls, so the last 5 pinned-only runs are local only. The `meko-card-fetch` runs are local-only by
  design (no conversation mirroring, knowledge base reads only), and their 30 runs are in the same trace.
  The shipped trace is hash-chained; `python3 -m hindsight.blackbox check --trace docs/results/trace-MEKO.jsonl`
  verifies it, and [docs/results/trace-chain.txt](docs/results/trace-chain.txt) shows the chain catching edits.
