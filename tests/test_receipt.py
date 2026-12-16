"""Receipt and serve tests: offline, no API key, no network beyond a loopback socket."""
import json
import os
import threading
import unittest
import urllib.request

from hindsight import blackbox, receipt, serve

TRACE = os.path.join(os.path.dirname(__file__), "..", "docs", "results", "trace-MEKO.jsonl")


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.runs = blackbox.load(TRACE)
        self.rid = next(k for k, v in self.runs.items() if v["result"] and v["run"]["condition"] == "pinned-only")

    def test_receipt_is_deterministic_and_verifies(self):
        a = receipt.build(self.rid, self.runs[self.rid], {"chain_ok": True, "lines_verified": 1475, "head": "x"})
        b = receipt.build(self.rid, self.runs[self.rid], {"chain_ok": True, "lines_verified": 1475, "head": "x"})
        self.assertEqual(a["receipt_hash"], b["receipt_hash"])
        self.assertTrue(receipt.verify(a))
        self.assertEqual(len(a["receipt_hash"]), 64)

    def test_receipt_hash_covers_content(self):
        a = receipt.build(self.rid, self.runs[self.rid])
        a["decision"]["final"] = "something else"
        self.assertFalse(receipt.verify(a))

    def test_receipt_carries_the_three_agents_and_the_rules(self):
        r = receipt.build(self.rid, self.runs[self.rid])
        self.assertEqual([s["agent"] for s in r["steps"]], ["intake", "policy", "approver"])
        self.assertTrue(r["rules_cited"], "the policy step cited no rules")
        self.assertIn(r["decision"]["matches_audit"], (True, False))
        self.assertTrue(r["request"])
        self.assertIn("Decision:", receipt.to_text(r))

    def test_receipt_does_not_carry_whole_prompts(self):
        r = receipt.build(self.rid, self.runs[self.rid])
        blob = json.dumps(r)
        self.assertNotIn("prompt_digest", blob)
        for step in r["steps"]:
            for item in step["retrieved"]:
                self.assertLessEqual(len(item["excerpt"]), 241)


class ServeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = serve.Store(TRACE)
        cls.rid = next(k for k, v in cls.store.runs.items() if v.get("result") and v["run"]["condition"] == "pinned-only")
        cls.httpd = serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.make_handler(cls.store))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
            return r.status, r.read().decode()

    def test_index_lists_runs(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("Decisions", body)
        self.assertIn(self.rid, body)

    def test_receipt_page(self):
        status, body = self.get(f"/r/{self.rid}")
        self.assertEqual(status, 200)
        for needle in ("audit says", "receipt hash", "hash chain", "1. intake agent", "3. approver agent"):
            self.assertIn(needle, body)

    def test_receipt_json_verifies(self):
        status, body = self.get(f"/r/{self.rid}.json")
        self.assertEqual(status, 200)
        self.assertTrue(receipt.verify(json.loads(body)))

    def test_raw_and_integrity_and_api(self):
        self.assertEqual(self.get(f"/t/{self.rid}")[0], 200)
        self.assertIn("Chain verified", self.get("/integrity")[1])
        self.assertEqual(self.get("/audit")[0], 200)
        items = json.loads(self.get("/api/decisions")[1])
        self.assertTrue(items and {"run_id", "final", "matches_audit"} <= set(items[0]))

    def test_unknown_run_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/r/does-not-exist")
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
