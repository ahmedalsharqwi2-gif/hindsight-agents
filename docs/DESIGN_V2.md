# Hindsight Agents v2 — design and work plan

Status: draft for the build. Author: build task, 16 December 2026.
Target: ContextCon (HackerEarth / YugabyteDB Meko), theme **Show Your Work**, deadline
**17 January 2027, 11:59 PM PT**. Current entry is Published and editable until the deadline.

---

## 1. Why the current entry cannot score above 9, and what has to change

The official weights are Meko 30, Impact 25, Technical execution 20, Innovation 15,
Presentation 10. Sanad's independent review (9 December, commit 0d1f3b1) scored the entry
5.5: Meko 4, Impact 5, Execution 7, Innovation 6, Presentation 7. Our own neutral review put
the ceiling at 8.0 for the same reason: the two heaviest criteria are the two weakest, and
no amount of polish on the other 45% moves the weighted average past 8.

Three specific causes, each verifiable in the repo at 8d04265:

1. **The headline finding is negative.** `docs/RESULTS.md` reports 28/30 with the rule card
   alone versus 28/30 with the card plus Meko retrieval, at +660 tokens per decision. Honest,
   but it answers a question the sponsor cannot reward: "does Meko raise accuracy at n=30
   with a 36-document corpus".
2. **Three of Meko's parts are unused, and the README says so in a line.** "Not used today:
   artifacts, Postgres-backed features, Meko's trace-and-resume." The judging criterion
   explicitly names artifacts, conversations, decision tracing, and *"Blending the use of
   data infrastructure, Postgres inside the context"*.
3. **There is no running application.** The deliverable is a CLI plus an offline HTML report,
   and the demo video is three cropped dashboard stills and tables. Technical execution is
   judged on "working demo", and the theme's published judging focus is a two-minute test a
   person performs, not a table they read.

## 2. The reframing: a decision receipt, and four numbers

Keep the name, the repo, the theme, and every honest caveat. Change what the project is for.

> **Hindsight Agents issues a decision receipt for every decision an agent team makes: what
> was asked, what each agent looked up, which rules it cited, what it decided, whether that
> matches the rule, what it cost, and a hash that ties the receipt to the recorded trace —
> readable by someone who has never seen the system, in two minutes.**

That is the theme's own question ("can a judge who has never seen the system explain one
decision from its trace within 2 minutes?"), so the project is now measured on the thing the
judges are told to measure.

Four claims, all produced by a script in the repo, all falsifiable:

| # | Claim | How it is measured | Where it lands |
|---|---|---|---|
| C1 | A non-technical reader can explain a decision from its receipt in under two minutes | N=8–12 outside participants, timed, comprehension checked against the audit answer; control arm reads the raw JSONL trace | Impact + theme fit |
| C2 | One decision's context is stored once and reused, not re-sent per agent and per session | `usageMetadata` totals per condition; tokens per decision; retrieval calls served from Meko | Meko + tokens |
| C3 | A receipt cannot be quietly edited, and the check is demonstrable | Hash chain over the trace; each receipt stored as a Meko artifact keyed by its hash; `tools.chain_trace demo` shows an edit caught at a named line | Innovation |
| C4 | A failed workflow resumes from its trace instead of starting over | Meko trace-and-resume on a deliberately failed run; the resumed run's receipt names the step it resumed from | Meko (trace-and-resume) |

C1 is the one that changes the score. C2–C4 are the Meko depth that the 30% criterion asks
for. C3 is what makes the receipt more than a web page.

**What we stop claiming:** that Meko raises decision accuracy. It does not, at this size, and
the entry says so in one line under the results table instead of leading with it.

## 3. Meko usage map (30%)

| Meko part | How v2 uses it | Evidence a judge can see |
|---|---|---|
| Knowledge base | Handbook, distractor documents, **and the rule card** live in the datapack; indexed once, retrieved per step | Datapack overview; `docs/results/meko-separation.txt` |
| Memory + promotion | Lessons written by agents after a miss, promoted to shared knowledge, retrieved before acting | 16 promoted lessons; trace shows the retrieval |
| Conversations + traces | Every agent turn saved as a conversation turn with `reasoning` (the agent's own account of the choice) and `track_token_usage` | Portal → Datapack → Conversations → **View execution trace**; screenshot in the demo |
| Artifacts | Each decision receipt is uploaded with `artifact_put`; the returned hash is what the receipt page cites, and `artifact_get` returns it byte-identical | `python3 -m tools.receipt_artifacts --verify` |
| **AMP (Postgres in the datapack)** | The structured audit store: `decisions`, `steps`, `retrievals`, `rules_cited` tables, written on every run; the audit report is a SQL query over them | `python3 -m tools.audit_sql` prints the query and its rows; the report page is generated from that query |
| Trace and resume | A failed run is resumed from its trace (Meko's trace-and-resume), not replayed locally | Demo segment; receipt shows `resumed_from` |
| Two datapacks | Context separation: the same decision answered differently from two team contexts | Existing `tools.meko_separation` |

Notes from the Meko docs (verified 16 December 2026, docs.mekodata.ai):
- Artifacts: `artifact_put` returns a content hash; `artifact_get` by hash; same file twice = same hash, one copy; artifacts expire unless re-read.
- AMP: a Postgres database inside a datapack; the owner creates it, chooses a `cluster_ip` (inside Meko) or `ingress_external` endpoint with an allow-list no broader than /24; the password is shown once.
- Quotas: Free is a **one-time** allowance (1,000 conversation turns, 1,000 knowledge searches, 1,000 context searches, 10,000 memory adds, 10 datapacks). Standard is monthly (10,000 turns, 5,000 knowledge searches, context search unmetered) at $25/month.
- The hackathon's official path for more capacity is the **Meko Credit Upgrade Requests** channel in the ContextCon Discord (linked from the HackerEarth page).

**Blocker:** the free tier is already spent on conversation turns. Traces in Conversations (C4
and the 30% criterion) need either a credit upgrade or one month of Standard. Everything else
in this plan works without it, so the build does not stop if the request is refused.

## 4. Architecture of v2

```
trace (JSONL, hash-chained)        <- unchanged, the recorder of record
  └── receipt.build()              <- deterministic, offline, hash over its own body
        ├── receipt page (serve)   <- the 2-minute artefact (C1)
        ├── artifact_put -> hash   <- stored whole in Meko (C3)
        └── AMP rows               <- decisions/steps/retrievals/rules (30% Postgres clause)
```

Rules that keep it honest:
- The receipt is derived **only** from the trace. No model call, no Meko call, so a judge with
  no keys gets exactly the numbers the submission quotes.
- The Meko path is additive: if Meko is unreachable, `serve` still works and says so.
- Every receipt page prints its own hash and the chain verdict, and links the raw steps, so a
  skeptical judge can check the summary against the record.

Shipped in this increment (branch `v2`, commit 4696cb1):
- `hindsight/receipt.py` — receipt body, canonical hash, plain-text rendering.
- `hindsight/serve.py` — stdlib web app: `/` list, `/r/<id>` receipt, `/r/<id>.json`, `/t/<id>`
  raw steps, `/audit`, `/integrity`, `/api/decisions`. No keys, no model calls.
- `tests/test_receipt.py` — 9 tests; suite is 27 and green.

Still to build, in slices, each with an acceptance test:

| Slice | Deliverable | Acceptance |
|---|---|---|
| S1 | Receipt artefact pipeline: `tools.receipt_artifacts` uploads each receipt to Meko, records `hash -> run_id`, `--verify` re-downloads and byte-compares | `--verify` passes for every run; a tampered local receipt fails |
| S2 | AMP audit store: schema + writer + `tools.audit_sql`; the `/audit` page generated from the SQL, not from Python | The same 30 rows come back from SQL and from the trace; a SQL query in the README reproduces the headline table |
| S3 | Traces in Conversations: every step as a turn with `reasoning`, `track_token_usage` per call; screenshot of the portal execution trace | Portal shows 3 agent turns per decision with token attribution |
| S4 | Resume: a run fails at the approver step on purpose; resume from the trace; receipt shows `resumed_from` | Resumed run completes; receipt and trace both name the resume point |
| S5 | Judge path polish: a "start here" page with three receipts (one right, one wrong, one resumed) and a 120-second route through them | A reviewer who has not seen the repo follows it without help |
| S6 | Measurement harness: `tools.measure_explain` (C1 protocol), `tools.measure_tokens` (C2), multi-seed run for the accuracy caveat | One command produces the numbers the entry quotes, with raw files committed |
| S7 | Demo video (real screen recording, 2–3 min), deck, README rewrite, entry text | Video shows the app running, no personal data, synthetic-voice disclosure if synthetic |

## 5. Measurement protocols

**C1, time to explain.** Recruit 8–12 people who are not engineers. Each gets one decision:
half see the receipt page, half see the raw JSONL trace, both on the same machine with no help
from us. Task: "explain what the agent decided and why, and whether it was right". Stopwatch
from first click to a correct spoken explanation, capped at 5 minutes. Record: seconds, whether
the explanation was correct (checked against the audit rule), and verbatim quotes. Report the
median and the full table, including anyone who failed. We do not coach, and we publish the
failures.

**C2, tokens.** Per condition, per decision: input+output tokens from `usageMetadata`; context
items retrieved and their size; tokens spent re-sending documents that Meko served instead.
Reported as a table with the same caveats as today (one seed for accuracy, n=30).

**C3, integrity.** The chain demo already exists (`docs/results/trace-chain.txt`). v2 adds the
artefact check: re-download each receipt by hash and byte-compare.

**C4, resume.** One failed run, resumed from the trace; the resumed decision and the original
are both in the results, and the receipt says which step it resumed from.

**What would falsify our claims:** if C1's median is not meaningfully below the control's, the
receipt is not the innovation and the entry says so; if C2's saving is mostly the rule card
rather than Meko retrieval, the entry says that too, as it does today.

## 6. Demo video (Presentation 10%, and it feeds Execution)

Real screen recording of the running app, 2:00–2:45, no slides except a 4-second title and a
4-second closing card. Route: open the receipt list → open the wrong decision → read the receipt
aloud as a non-engineer would ("it said manager, the rule says department head") → click raw
steps → show the hash and the chain check → show the same receipt in the Meko portal with its
execution trace → show the resume of the failed run → close on the measured numbers with their
limits. Synthetic voice disclosed if synthetic; no account emails, no browser chrome, no
personal data anywhere in frame.

## 7. Entry text changes

- Remove the "Not used today: artifacts, Postgres-backed features, Meko's trace-and-resume"
  line (it becomes false, and while it is true it is the single most expensive sentence in the
  entry).
- Lead with the receipt and the two-minute test; move the accuracy finding to a clearly labelled
  caveat under the results.
- Keep every INVALID row, interval and limitation. The judges are Meko engineers; honesty is
  the only thing here that cannot be discounted.
- Add: repository (already public, MIT), setup in one command, the receipt hash of the shipped
  trace, and the measurement commands.

## 8. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Meko credits refused | No Conversations traces, no resume | Build S1/S2 on the existing quota; ask again with the artifact demo attached; last resort one month of Standard ($25, Ahmed's decision) |
| No outside participants for C1 | Impact claim weakens | Use the room reviewers as a fallback arm and say so; ask Ahmed for 8 people |
| AMP endpoint unreachable from the sandbox | Postgres clause unproven | The `cluster_ip` endpoint is inside Meko; the writer runs from a GitHub Action if the sandbox cannot reach it |
| Time | Slices 5–7 are the score-bearing ones | S1–S4 by 28 December, measurement and video in the first week of January |

## 9. Decisions this plan needs from Ahmed

1. Meko capacity: wait on the Discord request, or one month of Standard at $25 (money).
2. Outside participants for the two-minute test (contacting people in his name).
3. Narration: his voice or synthetic.
4. Scope: keep the procurement domain, or present the receipt as domain-general (recommended).
5. Target: Grand prize framing, with the shared-memory award as a secondary story.
