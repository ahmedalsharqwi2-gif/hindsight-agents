# Review brief — Hindsight Agents (ContextCon, Challenge 7 "Show Your Work")

For the room. Read in two minutes, score at the end. Everything claimed here has a file behind it.

## What you are reviewing

* **Entry:** Hindsight Agents, submitted 11 December 2026 under Challenge 7. It scored 4 / 4 / 5.1 / 3.5
  in the December room review, the weakest of our entries. Target: raise it before 17 January 2027,
  9:30 AM Pacific (the deadline on the challenge page; not 23:59).
* **Video (this version):** `/downloads/hindsight-demo-v2-3.mp4` — 120 s, 12 scenes, English voice,
  two real product screenshots. Not final: one Meko portal scene is still missing.
* **Repo:** https://github.com/ahmedalsharqwi2-gif/hindsight-agents — public, MIT. The new work is on
  branch `meko-artifacts-resume`; `main` is untouched at the December state.
* **Submission text (draft):** `docs/submission.md`, marked draft, with `[PENDING]` where a number is
  not recorded yet.

## What changed since the December version

1. **The rule card is stored as a Meko artifact** (content-addressed, read back byte for byte) and the
   same hash is unreadable from a second datapack. Code: `hindsight/artifacts.py`, `tools/meko_artifact.py`.
2. **A run can be resumed from its Meko checkpoint**: each finished step is a memory, the resume reads
   it back and restores the step instead of re-deriving it. Code: `hindsight/checkpoint.py`,
   `tools/resume_demo.py`.
3. **Traceability is measured instead of accuracy claimed**: `tools/traceability.py`.
4. **A two-minute explainer with real product scenes**, and a plan for one more Meko scene.
5. **Rebuild tooling** for the Meko side (`tools/rebuild_datapack.py`), because the December datapack
   became unreachable (see weaknesses).

## Numbers, and where each comes from

| Claim | Value | Source |
|---|---|---|
| Card alone vs card + Meko retrieval | 28/30 vs 28/30, +666 tokens | `docs/RESULTS.md` |
| Card fetched from Meko instead of the local file | 29/30 at 2,556 tokens | `docs/RESULTS.md` |
| Full handbook baseline | 29/30 at about 24,100 tokens | `docs/RESULTS.md` |
| Decisions that cite only retrieved rules | 293 / 295 | `docs/results/traceability.md` |
| Steps to explain one decision | 3 | same file |
| Offline tests | 26 passing | `python3 -m unittest discover tests` |

## What is already known to be weak

* **No accuracy gain from Meko.** At n=30 the intervals overlap; the entry says so on screen and in
  the README.
* **The December Meko datapack is unreachable.** Both stored API keys return 401 and the account they
  belonged to has no datapacks. The rebuild is approved; it needs an API key from Ahmed.
* **Synthetic data.** No real users, no real decision log yet. That is the weakest judging criterion
  (impact 25%) and this version does not fix it.
* **The hash chain is not a signature.** It shows the shipped file was not edited line by line; it
  cannot prove the run happened.
* **Lessons are written after the model saw the correct label.** A real deployment would not have that.

## What to score

1. After watching the video once, can you explain one decision from it without help? (The challenge's
   own test.)
2. Does every number in the video appear in a file above?
3. Is the Meko use real work or decoration?
4. **Score out of 10, and the single change that would move it most.**
