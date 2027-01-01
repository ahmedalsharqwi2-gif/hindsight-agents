"""Offline tests for the artifact store and the checkpoint/resume path: no API key, no network.

Meko is replaced by a fake that keeps the documented shapes (REST paths for artifacts, the
memory tools for checkpoints), so these tests check our client and our resume logic, not Meko.
"""
import json
import os
import tempfile
import unittest

from hindsight import artifacts, chain
from hindsight.checkpoint import Checkpointer
from hindsight.pipeline import StepFailed, Tracer, run_case
from hindsight.scenario import make_cases


class FakeMeko:
    """Enough of Meko for these tests: content-addressed artifacts per datapack, memories by id."""

    def __init__(self, datapack_id="dp-a"):
        self.datapack_id = datapack_id
        self.artifacts = {}
        self.memories = {}
        self._n = 0
        self.calls = []

    # REST
    def rest(self, method, path, body=None):
        from hindsight.meko import MekoHTTPError
        parts = path.strip("/").split("/")
        assert parts[0] == "datapacks", path
        dp = parts[1]
        if parts[2] != "artifacts":
            raise AssertionError(f"unexpected path {path}")
        if method == "POST":
            import base64, hashlib
            raw = base64.b64decode(body["content_base64"])
            h = hashlib.sha256(raw).hexdigest()
            rec = {"content_hash": h, "filename": body["filename"], "content_type": body["content_type"],
                   "size_bytes": len(raw), "stored_in": "db", "content_base64": body["content_base64"]}
            self.artifacts[(dp, h)] = rec
            return {"data": rec}
        if method == "GET":
            rec = self.artifacts.get((dp, parts[3]))
            if not rec:
                raise MekoHTTPError("GET", path, 404, json.dumps({"error": {"code": "ARTIFACT_NOT_FOUND"}}))
            return {"data": rec}
        if method == "DELETE":
            self.artifacts.pop((dp, parts[3]), None)
            return {"data": {"content_hash": parts[3]}}
        raise AssertionError(method)

    # MCP
    def call(self, tool, **args):
        self.calls.append(tool)
        if tool == "memory_add":
            self._n += 1
            mid = f"mem-{self._n}"
            self.memories[mid] = {"text": args["text"], "metadata": args.get("metadata") or {}, "run_id": args.get("run_id")}
            return {"memory_id": mid, "data": {"memory_id": mid}}
        if tool == "memory_get_by_id":
            m = self.memories.get(args["memory_id"])
            if not m:
                raise AssertionError(f"no memory {args['memory_id']}")
            return {"data": {"memory_id": args["memory_id"], "text": m["text"], "metadata": m["metadata"]}}
        if tool == "datapack_list":
            return {"data": {"items": [{"datapack_id": "dp-a"}, {"datapack_id": "dp-b"}]}}
        raise AssertionError(tool)


class FakeLLM:
    """Counts calls; every agent answers the same shape the pipeline reads."""

    def __init__(self):
        self.calls = 0

    def generate_json(self, system, prompt, max_retries=0):
        self.calls += 1
        return ({"decision": "MANAGER", "proposed_label": "MANAGER", "rationale": "r"},
                {"input_tokens": 100, "output_tokens": 10, "total_tokens": 110, "model": "fake"})


class ArtifactStore(unittest.TestCase):
    def setUp(self):
        self.meko = FakeMeko()
        self.dir = tempfile.mkdtemp()
        self.card = os.path.join(self.dir, "card.md")
        open(self.card, "w").write("POL-02: up to 250 USD = AUTO_APPROVE.\n")

    def test_roundtrip_is_byte_identical(self):
        rec = artifacts.roundtrip(self.meko, self.card, "pinned-rule-card.md")
        self.assertTrue(rec["identical"])
        self.assertEqual(rec["sha256_local"], rec["content_hash"])
        self.assertEqual(rec["sha256_artifact"], rec["content_hash"])
        self.assertEqual(rec["size_bytes"], os.path.getsize(self.card))

    def test_same_bytes_same_hash(self):
        a = artifacts.roundtrip(self.meko, self.card)
        b = artifacts.roundtrip(self.meko, self.card)
        self.assertEqual(a["content_hash"], b["content_hash"])

    def test_another_datapack_cannot_read_the_hash(self):
        rec = artifacts.roundtrip(self.meko, self.card)
        miss = artifacts.missing_in(self.meko, rec["content_hash"], "dp-b")
        self.assertFalse(miss["found"])
        self.assertEqual(miss["status"], 404)
        self.assertIn("ARTIFACT_NOT_FOUND", miss["body"])

    def test_card_provider_serves_the_artifact_and_records_the_fetch(self):
        rec = artifacts.roundtrip(self.meko, self.card)
        card = artifacts.ArtifactCard(self.meko, rec["content_hash"])
        card.start_case("h-001")
        items = card.get("q", "policy")
        self.assertEqual(items[0]["source"], "meko_artifact")
        self.assertEqual(items[0]["text"], open(self.card).read())
        self.assertEqual(card.fetches[-1]["chars"], len(open(self.card).read()))
        self.assertEqual(card.get("q", "intake"), [])  # intake gets no rules

    def test_missing_artifact_means_no_rules_and_is_recorded(self):
        card = artifacts.ArtifactCard(self.meko, "0" * 64)
        card.start_case("h-001")
        self.assertEqual(card.get("q", "policy"), [])
        self.assertFalse(card.fetches[-1]["ok"])
        self.assertEqual(card.fetches[-1]["status"], 404)


class CheckpointResume(unittest.TestCase):
    def setUp(self):
        self.meko = FakeMeko()
        self.dir = tempfile.mkdtemp()
        self.case = make_cases(30, 11 + 1000)[0]
        self.case.id = "h" + self.case.id[4:]

    def _ctx(self):
        from hindsight.pinned_only import PinnedOnly
        return PinnedOnly("POL-02: up to 250 USD = AUTO_APPROVE.")

    def test_checkpoint_is_a_meko_memory(self):
        ck = Checkpointer(self.meko, "run-1", out_dir=self.dir)
        ck.save(0, {"case_id": "h-001", "upstream": {"intake": {"amount": 1}}})
        pointer = json.load(open(ck.pointer_path))
        self.assertEqual(pointer["memory_id"], "mem-1")
        state, mid = ck.load()
        self.assertEqual(mid, "mem-1")
        self.assertEqual(state["step"], 0)
        self.assertEqual(state["upstream"]["intake"]["amount"], 1)

    def test_resume_restores_finished_steps_and_runs_only_the_rest(self):
        llm = FakeLLM()
        ck = Checkpointer(self.meko, "run-2", out_dir=self.dir)
        part1 = os.path.join(self.dir, "p1.jsonl")
        with self.assertRaises(StepFailed):
            run_case(self.case, llm, self._ctx(), Tracer(part1, mirror=False), "resume-demo",
                     run_id="run-2", checkpointer=ck, fail_at=0)
        self.assertEqual(llm.calls, 1)

        state, mid = ck.load()
        part2 = os.path.join(self.dir, "p2.jsonl")
        res = run_case(self.case, llm, self._ctx(), Tracer(part2, mirror=False), "resume-demo",
                       start=dict(state, memory_id=mid))
        self.assertEqual(llm.calls, 3)          # one before the stop, two after
        self.assertEqual(res["llm_calls"], 3)   # totals carried across the resume
        self.assertEqual(res["restored_steps"], 1)
        self.assertTrue(res["resumed"])

        lines = [json.loads(l) for l in open(part2) if l.strip()]
        steps = [l for l in lines if l["type"] == "step"]
        self.assertEqual([s["step"] for s in steps], [0, 1, 2])
        self.assertIn("restored_from_memory", steps[0])
        self.assertNotIn("restored_from_memory", steps[1])

        self.assertTrue(chain.verify(part2)["ok"])
        from hindsight import blackbox
        problems = blackbox.check_trace(blackbox.load(part2)["run-2"])
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
