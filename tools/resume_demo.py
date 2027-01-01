#!/usr/bin/env python3
"""Stop a run on purpose, then finish it from its Meko checkpoint.

    export MEKO_API_KEY=... GEMINI_API_KEYS=...
    python3 -m tools.resume_demo

The run stops after the first step, as a failed run would. The checkpoint it wrote lives in Meko
(a memory), and only its id is kept locally. The resume reads that memory back and continues from
the second step: the finished step is restored into the new trace from the checkpoint, not
re-derived by the model, so the resumed run pays for the remaining steps only.

Recorded in docs/results/resume.json:
  * the memory id the checkpoint went into, and the run id it belongs to
  * how many steps were restored, and how many the model actually re-ran
  * the tokens and model calls the resume spent, against the tokens the restored step cost the first time
  * the resumed trace verified by `blackbox check` and by the hash chain, so the restored trace is
    complete and checkable rather than a partial file
Nothing here claims a quality gain: it is the same pipeline, resumed.
"""
from __future__ import annotations

import json
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hindsight import blackbox, chain  # noqa: E402
from hindsight.checkpoint import Checkpointer  # noqa: E402
from hindsight.llm import LLM  # noqa: E402
from hindsight.meko import Meko  # noqa: E402
from hindsight.pinned_only import PinnedOnly  # noqa: E402
from hindsight.pipeline import StepFailed, Tracer, run_case  # noqa: E402
from hindsight.scenario import make_cases  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = os.path.join(ROOT, "docs", "results", "pinned_card.txt")
OUT = os.path.join(ROOT, "docs", "results", "resume.json")
PART1 = os.path.join(ROOT, "runs", "resume-part1.jsonl")
PART2 = os.path.join(ROOT, "runs", "resume-part2.jsonl")


def main() -> None:
    held = make_cases(30, 11 + 1000)
    case = held[0]
    case.id = "h" + case.id[4:]
    card = open(CARD).read()
    llm = LLM()
    meko = Meko()
    meko.connect()

    run_id = f"resume-demo-{case.id}-{uuid.uuid4().hex[:6]}"
    record: dict = {"run_id": run_id, "case_id": case.id, "datapack_id": meko.datapack_id, "truth": case.truth_label}

    ck = Checkpointer(meko, run_id, out_dir=os.path.join(ROOT, "runs", "checkpoints"))
    try:
        run_case(case, llm, PinnedOnly(card), Tracer(PART1, mirror=False), "resume-demo",
                 run_id=run_id, checkpointer=ck, fail_at=0)
    except StepFailed as e:
        record["stopped"] = str(e)
        print(f"stopped on purpose: {e}")

    state, memory_id = ck.load()
    record["checkpoint"] = {"memory_id": memory_id, "step": state.get("step"),
                            "pointer": os.path.relpath(ck.pointer_path, ROOT)}
    print(f"checkpoint memory {memory_id} holds step {state.get('step')}")

    first_tokens = int(state.get("input_tokens") or 0) + int(state.get("output_tokens") or 0)
    res = run_case(case, llm, PinnedOnly(card), Tracer(PART2, mirror=False), "resume-demo",
                   start=dict(state, memory_id=memory_id))
    res.pop("_steps", None)
    record["resumed"] = res
    record["restored_steps"] = res.get("restored_steps")
    record["steps_re_run"] = res.get("llm_calls")
    record["tokens_before_stop"] = first_tokens
    record["tokens_after_resume"] = res.get("total_tokens")
    record["tokens_not_paid_twice"] = first_tokens
    print(f"resumed: final={res['final']} truth={res['truth']} correct={res['correct']} "
          f"restored={res.get('restored_steps')} re-ran={res.get('llm_calls')} steps")

    runs = blackbox.load(PART2)
    problems = blackbox.check_trace(runs[run_id]) if run_id in runs else ["run missing from the resumed trace"]
    ch = chain.verify(PART2)
    record["verification"] = {"blackbox_check": problems, "chain_ok": ch["ok"], "chained": ch["chained"], "lines": ch["lines"]}
    print(f"check: {len(problems)} problem(s), chain ok={ch['ok']} ({ch['chained']}/{ch['lines']} lines)")

    with open(OUT, "w") as fh:
        json.dump(record, fh, indent=2, default=str)
    print(f"wrote {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
