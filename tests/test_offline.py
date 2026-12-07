"""Offline smoke test: no API key, no network. Run: python3 -m unittest discover tests"""
import os, tempfile, unittest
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

    def test_ground_truth_engine(self):
        from hindsight.scenario import make_cases
        cases = make_cases(5, 1)
        self.assertEqual(len(cases), 5)
        self.assertTrue(all(c.truth_label for c in cases))


if __name__ == "__main__":
    unittest.main()
