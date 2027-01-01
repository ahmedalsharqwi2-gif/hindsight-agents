# Demo script v2 — one decision, two minutes

Draft, 1 January 2027. Supersedes `docs/DEMO_SCRIPT.md` when the new recording is made. Nothing in
the narration goes beyond what the repo records; the numbers below are the ones in
`docs/RESULTS.md` and `docs/results/trace-MEKO.jsonl`.

The challenge's own test is: *can a judge who has never seen the system explain one decision from
its trace within 2 minutes?* So the video follows one decision end to end and says nothing else.
No personal email appears in any frame: the Meko dashboard is not shown in this cut.

| Time | On screen | Narration |
|---|---|---|
| 0:00–0:10 | Title card: "Hindsight Agents — one decision, explained" | "An agent approved a purchase. Two minutes from now you will be able to explain why." |
| 0:10–0:25 | The request text, verbatim from the trace: Sofia in Marketing, monitors from Lenovate, $8.8k | "This is the request. It is synthetic, like everything in this build." |
| 0:25–0:50 | Step 1 in the audit report: what intake looked up, the fields it extracted, its token cost | "Step one reads the request. The trace keeps what it looked up, what it understood, and what it cost: 288 tokens in, 100 out." |
| 0:50–1:15 | Step 2: the rule card, then POL-01 and POL-02 highlighted, effective USD 8,800, proposed DEPT_HEAD | "Step two opens the rule card. POL-02 says over 2,500 and up to 10,000 US dollars goes to the department head. 8,800 is in that band, so the policy agent proposes DEPT_HEAD." |
| 1:15–1:35 | Step 3: the approver's decision, then `check` printing the head hash | "Step three decides DEPT_HEAD. Now the part that matters for an audit: every line of this file carries the hash of the line before it. Change one field and the check names the line. Try it: the repo ships a broken copy and the output that catches it." |
| 1:35–1:50 | Results table, the pinned-only row next to the card-plus-Meko row | "Here is what this build does not claim. The rule card alone scored 28 of 30. The card plus Meko retrieval also scored 28 of 30, for about 660 more tokens a decision. Meko did not make the decisions more accurate." |
| 1:50–2:00 | Repo page, the five-minute quick look, MIT licence | "What Meko did buy is one place for the rules, the lessons and the trace. The repo is public, MIT, and the five-minute check needs no keys and no account." |

## Beats to add once the Meko runs are recorded

* **The card as an artifact** (after `tools/meko_artifact`): show the artifact's content hash next to
  the local file's SHA-256, and the second datapack returning `404 ARTIFACT_NOT_FOUND` for the same
  hash. One sentence: "the card lives in the datapack, and a different datapack cannot see it."
* **The resume** (after `tools/resume_demo`): stop a run after step one, then resume it from the
  checkpoint in Meko, and show the resumed trace passing `check`. One sentence: "the first step was
  restored from Meko, not paid for twice."

## Rules for this recording

* Every number read out loud must be in `docs/RESULTS.md` or a recorded file in `docs/results/`.
* No accuracy claim that the table does not show, in any frame or sentence.
* Synthetic voice, disclosed on screen; the voice is not the author's.
* Re-watch the full cut twice before publishing, once with sound.
