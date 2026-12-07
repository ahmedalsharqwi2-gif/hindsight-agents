"""Offline smoke test: no API key, no network. Run: python3 -m unittest discover tests"""
import json, os, tempfile, unittest
from hindsight import blackbox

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


if __name__ == "__main__":
    unittest.main()
