"""Offline smoke test: no API key, no network. Run: python3 -m unittest discover tests"""
import json, os, tempfile, unittest
from hindsight import blackbox
from hindsight import chain

TRACE = os.path.join(os.path.dirname(__file__), "..", "docs", "results", "trace-MEKO.jsonl")


class Offline(unittest.TestCase):
    def test_why_and_report(self):
        runs = blackbox.load(TRACE)
        rid = next(k for k, v in runs.items() if v["result"] and v["run"]["condition"] == "pinned-only")
        text = blackbox.explain(runs[rid])
        self.assertIn("Final decision", text)
        html = blackbox.to_html([(rid, runs[rid], None)], "test")
        self.assertIn("retrieved passage", html)
        self.assertNotIn("Live replay", html)

    def test_report_escapes_untrusted_fields(self):
        runs = blackbox.load(TRACE)
        rid = next(k for k, v in runs.items() if v["result"] and v["run"]["condition"] == "pinned-only")
        run = json.loads(json.dumps(runs[rid]))
        bad = "<script>alert(1)</script>"
        run["result"]["final"] = bad
        run["result"]["truth"] = bad
        run["result"]["total_tokens"] = bad
        run["steps"][1]["output"]["effective_usd"] = bad
        run["steps"][1]["output"]["proposed_label"] = bad
        run["steps"][0]["query"] = bad
        run["run"]["text"] = bad
        cf = {"old_final": bad, "new_final": bad}
        html = blackbox.to_html([(rid, run, cf)], bad)
        self.assertNotIn("<script>", html)

    def test_replay_rejects_bad_step(self):
        runs = blackbox.load(TRACE)
        rid = next(k for k, v in runs.items() if v["result"])
        for bad in (-1, 3, 99):
            with self.assertRaises(ValueError):
                blackbox.replay(runs[rid], None, bad)

    def test_ground_truth_engine(self):
        from hindsight.scenario import make_cases
        cases = make_cases(5, 1)
        self.assertEqual(len(cases), 5)
        self.assertTrue(all(c.truth_label for c in cases))



class TraceChecks(unittest.TestCase):
    def _clean(self):
        runs = blackbox.load(TRACE)
        rid = next(k for k, v in runs.items() if v["result"] and not blackbox.check_trace(v))
        return json.loads(json.dumps(runs[rid]))

    def test_clean_run_passes(self):
        self.assertEqual(blackbox.check_trace(self._clean()), [])

    def test_missing_step_is_caught(self):
        run = self._clean()
        del run["steps"][1]
        self.assertTrue(any("step numbers" in p for p in blackbox.check_trace(run)))

    def test_reordered_steps_are_caught(self):
        run = self._clean()
        run["steps"][0], run["steps"][1] = run["steps"][1], run["steps"][0]
        self.assertTrue(any("step numbers" in p or "agent order" in p for p in blackbox.check_trace(run)))

    def test_duplicated_step_is_caught(self):
        run = self._clean()
        run["steps"].append(run["steps"][2])
        self.assertTrue(blackbox.check_trace(run))

    def test_altered_final_is_caught(self):
        run = self._clean()
        run["result"]["final"] = "REJECT" if run["result"]["final"] != "REJECT" else "CFO"
        self.assertTrue(any("approver step decided" in p for p in blackbox.check_trace(run)))

    def test_altered_correct_flag_is_caught(self):
        run = self._clean()
        run["result"]["correct"] = not run["result"]["correct"]
        self.assertTrue(any("correct flag" in p for p in blackbox.check_trace(run)))

    def test_uncited_rule_is_caught(self):
        run = self._clean()
        run["steps"][1]["output"]["applicable_rules"] = list(run["steps"][1]["output"].get("applicable_rules", [])) + ["POL-99"]
        self.assertTrue(any("POL-99" in p for p in blackbox.check_trace(run)))

    def test_known_findings_in_shipped_trace(self):
        """The shipped trace has exactly two runs that cite POL-01 without retrieving it; the check reports them, nothing is hidden."""
        bad = [k for k, v in blackbox.load(TRACE).items() if (v["result"] or v["steps"]) and blackbox.check_trace(v)]
        self.assertEqual(len(bad), 2, bad)

    # ---- hash chain over the trace

    def test_shipped_trace_chain_verifies(self):
        r = chain.verify(TRACE)
        self.assertTrue(r["ok"], r["problems"][:3])
        self.assertEqual(r["chained"], r["lines"])

    def _sealed(self, n=5):
        recs = [json.loads(l) for l in open(TRACE) if l.strip()][:n]
        d = tempfile.mkdtemp()
        p = os.path.join(d, "t.jsonl")
        with open(p, "w") as fh:
            for rec in chain.seal_lines([{k: v for k, v in r.items() if k not in chain.CHAIN_FIELDS} for r in recs]):
                fh.write(json.dumps(rec) + "\n")
        return p

    def test_chain_catches_an_edited_line(self):
        p = self._sealed()
        lines = open(p).readlines()
        rec = json.loads(lines[2]); rec["tampered"] = 1
        lines[2] = json.dumps(rec) + "\n"
        open(p, "w").writelines(lines)
        r = chain.verify(p)
        self.assertFalse(r["ok"])
        self.assertEqual(r["first_bad"], 3)
        self.assertTrue(any("edited" in x for x in r["problems"]))

    def test_chain_catches_a_deleted_line(self):
        p = self._sealed()
        lines = open(p).readlines()
        del lines[2]
        open(p, "w").writelines(lines)
        r = chain.verify(p)
        self.assertFalse(r["ok"])
        self.assertEqual(r["first_bad"], 3)

    def test_chain_catches_swapped_lines(self):
        p = self._sealed()
        lines = open(p).readlines()
        lines[1], lines[2] = lines[2], lines[1]
        open(p, "w").writelines(lines)
        self.assertFalse(chain.verify(p)["ok"])

    def test_chain_catches_an_unchained_line(self):
        p = self._sealed()
        rec = json.loads(open(p).readline())
        rec.pop("h"); rec.pop("prev")
        with open(p, "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        r = chain.verify(p)
        self.assertFalse(r["ok"])
        self.assertTrue(any("no chain fields" in x for x in r["problems"]))

    def test_tracer_writes_a_verifiable_chain(self):
        from hindsight.pipeline import Tracer
        d = tempfile.mkdtemp(); p = os.path.join(d, "trace.jsonl")
        t = Tracer(p)
        t._w({"type": "run", "run_id": "x"})
        t._w({"type": "result", "run_id": "x"})
        r = chain.verify(p)
        self.assertTrue(r["ok"], r["problems"])
        self.assertEqual(r["chained"], 2)


if __name__ == "__main__":
    unittest.main()
