# Hindsight: design

A small multi-agent system (purchase approvals at a fictional company, synthetic data) with three add-ons.

* **A. Black box.** Every step of every agent is written to a local JSONL trace: query, retrieved context (source, id, score, text), prompt, output, token usage. `blackbox why` and `blackbox report` read only that trace (offline). `blackbox replay` re-runs agents from a recorded step with a new model call. For some conditions the steps are also mirrored to Meko conversations (lossy, see README).
* **B. Lesson exchange.** When the audit shows an agent was wrong on a training case, that agent writes a short lesson into Meko memory (`memory_add`), promoted to the datapack (`memory_promote`). Lessons are read with `knowledgebase_search`; `context_search` does not surface them because of its distance floor.
* **C. Token report.** Real `usageMetadata` token counts per call, summed per decision. Also sent to Meko with `track_token_usage` for mirrored runs.

## Pipeline
intake (free text to fields) -> policy (rules, effective USD, proposed label) -> approver (final label and plain reason). Labels: AUTO_APPROVE, MANAGER, DEPT_HEAD, CFO, SECURITY_REVIEW, REJECT.

## Ground truth
A deterministic rule engine (`scenario.py`) implements the handbook and is the audit. The agents never see it. Requests are seeded and include traps: currency conversion, monthly prices (x12), repeat orders within 30 days, inclusive threshold edges, unapproved software vendors, the 6-hour business class edge, outages.

## Conditions
Held-out set of 30 cases, same for every condition: full handbook; Meko retrieval only; pinned rule card plus Meko retrieval; pinned card only (ablation); each of the retrieval variants with lessons. Training pass of 24 cases writes the lessons. See docs/RESULTS.md for numbers and notes.

## Trace integrity

Each trace line is hash-chained: `prev` is the previous line's hash, `h` is SHA-256 over `prev` and the canonical
JSON of the record. The writer (`hindsight.pipeline.Tracer`) continues an existing chain when it appends, and the
verifier (`hindsight.chain.verify`, run by `blackbox check`) reports the first line that does not match: an edited
field, a deleted line, a reordered pair, or a line appended without a chain. This is evidence of edits to the shipped
file. It is not a signature and not proof that a run happened, because anyone can rebuild a chain from edited content.

## Limits
* Synthetic company, handbook, distractors and requests.
* One free model, one seed, n=30: a one-case gap is within noise.
* Lessons are model-written after seeing the correct label (oracle feedback).
* The rule card is stored as a Meko artifact as well as a local file (`hindsight/artifacts.py`), and a
  second datapack cannot read the same content hash.
* The trace reader is local. In our measurement there is no measurable difference at n=30 between the card alone and the card plus Meko retrieval (28/30 vs 28/30, overlapping intervals).
* Replay (`blackbox replay`) is local re-execution, not a Meko resume. A separate resume path exists
  (`hindsight/checkpoint.py`, `tools/resume_demo.py`): each finished step is a Meko memory, and a resumed
  run restores the finished steps from it instead of re-deriving them. Its recorded live run is pending
  until the datapack is rebuilt; see the README.
* Built with AI assistance; the demo voiceover is synthetic text-to-speech.
