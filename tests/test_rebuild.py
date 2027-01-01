"""Offline smoke test for the rebuild script: the orchestration runs end to end against a fake Meko.

It checks the order and the bookkeeping (state file, docs uploaded once, card stored, lessons written,
held-out rows recorded, summary written), not Meko itself. The live run is `python3 -m tools.rebuild_datapack`.
"""
import json
import os
import tempfile
import unittest
from unittest import mock

import tools.rebuild_datapack as rb


class FakeMeko:
    def __init__(self):
        self.datapack_id = None
        self.calls = []
        self.uploaded = []

    def connect(self):
        return {"ok": True}

    def call(self, tool, **kw):
        self.calls.append(tool)
        if tool == "conversation_create":
            return {"conversation_id": "conv-1"}
        if tool == "knowledgebase_search":
            return {"results": [{"document_name": "pinned-rule-card.md"}]}
        return {"memory_id": "mem-1"}

    def rest(self, method, path, body=None):
        return {"data": []}

    def upload_knowledge(self, filename, data, content_type="text/markdown"):
        self.uploaded.append(filename)
        return {"status_url": "s"}

    def wait_indexed(self, url, timeout=0):
        return {"state": "completed"}


class FakeLLM:
    def generate_json(self, system, prompt, max_retries=0):
        return ({"lesson": "When a request names a vendor, check the registry first.", "rule": "POL-04",
                 "decision": "MANAGER", "proposed_label": "MANAGER"},
                {"input_tokens": 10, "output_tokens": 2, "total_tokens": 12, "model": "fake"})


def fake_run_case(case, llm, ctx, tracer, condition, **kw):
    return {"run_id": f"r-{case.id}", "case_id": case.id, "condition": condition, "final": "MANAGER",
            "truth": case.truth_label, "correct": False, "intake_bad_fields": [], "policy_label": "MANAGER",
            "input_tokens": 10, "output_tokens": 2, "total_tokens": 12, "llm_calls": 3,
            "_steps": [{"step": 0, "agent": "intake", "output": {}}, {"step": 1, "agent": "policy", "output": {}},
                       {"step": 2, "agent": "approver", "output": {}}]}


class Rebuild(unittest.TestCase):
    def test_end_to_end_bookkeeping(self):
        d = tempfile.mkdtemp()
        meko = FakeMeko()
        with mock.patch.multiple(rb, STATE=os.path.join(d, "state.json"), OUT=os.path.join(d, "rebuild.json"),
                                 TRACE=os.path.join(d, "trace.jsonl"), CARD=os.path.join(d, "card.txt"),
                                 Meko=lambda: meko, LLM=lambda: FakeLLM(),
                                 find_or_create=lambda m, name, desc="": f"dp-{name}",
                                 upload=lambda m, dp, name, data: None,
                                 run_case=fake_run_case,
                                 artifacts=mock.Mock(roundtrip=lambda *a, **k: {"content_hash": "h" * 64, "identical": True},
                                                     fetch_text=lambda *a, **k: "card")):
            open(os.path.join(d, "card.txt"), "w").write("POL-02: up to 250 USD = AUTO_APPROVE.")
            os.environ["REBUILD_CASES"] = "1"
            rb.main([])
            out = json.load(open(os.path.join(d, "rebuild.json")))
            state = json.load(open(os.path.join(d, "state.json")))

        self.assertEqual(out["datapacks"], {"main": "dp-hindsight", "second": "dp-hindsight-team-b"})
        self.assertEqual(out["documents"], 37)  # 36 documents plus the rule card as a knowledge document
        self.assertEqual(out["card_artifact"]["content_hash"], "h" * 64)
        self.assertEqual(out["heldout"]["n"], 1)
        self.assertGreaterEqual(out["lessons"], 1)
        self.assertEqual(len(state["heldout"]), 1)
        self.assertIn("rebuilt", out["note"])
        self.assertIn("memory_promote", meko.calls)


if __name__ == "__main__":
    unittest.main()
