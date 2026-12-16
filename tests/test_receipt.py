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


class ExportTests(unittest.TestCase):
    """The static judge path: same pages, no server, hashes must match the live ones."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from tools import export_receipts
        cls.tmp = tempfile.mkdtemp()
        cls.out = os.path.join(cls.tmp, "receipts")
        argv = ["export_receipts", "--trace", TRACE, "--out", cls.out]
        old = __import__("sys").argv
        __import__("sys").argv = argv
        try:
            export_receipts.main()
        finally:
            __import__("sys").argv = old

    def test_index_and_pages_exist(self):
        self.assertTrue(os.path.isfile(os.path.join(self.out, "index.html")))
        pages = os.listdir(os.path.join(self.out, "r"))
        self.assertEqual(len(pages), 3)
        self.assertTrue(all(p.endswith(".html") for p in pages))

    def test_manifest_hashes_match_recomputed_receipts(self):
        manifest = json.load(open(os.path.join(self.out, "manifest.json")))
        self.assertTrue(manifest["chain"]["chain_ok"])
        runs = blackbox.load(TRACE)
        for rid, h in manifest["receipts"].items():
            self.assertEqual(receipt.build(rid, runs[rid], manifest["chain"])["receipt_hash"], h)

    def test_page_carries_hash_and_no_prompt_dumps(self):
        page = open(os.path.join(self.out, "r", "pinned-only-h-012-a5055e.html")).read()
        self.assertIn("does not match", page)
        self.assertIn("Receipt hash", page.replace("receipt hash", "Receipt hash"))
        self.assertNotIn("prompt_digest", page)


if __name__ == "__main__":
    unittest.main()


class AmpTests(unittest.TestCase):
    """The structured store must agree with the trace, and the report must come from SQL."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        from hindsight import amp
        cls.tmp = tempfile.mkdtemp()
        cls.db = os.path.join(cls.tmp, "audit.db")
        cls.rows = amp.rows_from_trace(TRACE, {"chain_ok": True})
        from tools import amp_load
        import sys
        old = sys.argv
        sys.argv = ["amp_load", "--trace", TRACE, "--sqlite", cls.db]
        try:
            amp_load.main()
        except SystemExit:
            pass
        finally:
            sys.argv = old

    def test_row_counts_match_the_trace(self):
        import sqlite3
        con = sqlite3.connect(self.db)
        try:
            for table in ("decisions", "steps", "retrievals", "rules_cited"):
                n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                self.assertEqual(n, len(self.rows[table]), table)
        finally:
            con.close()

    def test_headline_query_matches_the_trace(self):
        import sqlite3
        from hindsight import amp
        con = sqlite3.connect(self.db)
        try:
            got = dict(con.execute(amp.QUERIES["headline_by_condition"]).fetchall() and
                       [(r[0], r[2]) for r in con.execute(amp.QUERIES["headline_by_condition"]).fetchall()])
            want = {}
            for d in self.rows["decisions"]:
                want.setdefault(d["condition"], 0)
                want[d["condition"]] += 1 if d["matches_audit"] else 0
            self.assertEqual(got, want)
        finally:
            con.close()

    def test_sql_literal_escapes_quotes(self):
        from hindsight import amp
        self.assertEqual(amp.sql_literal("it's"), "'it''s'")
        self.assertEqual(amp.sql_literal(None), "NULL")
        self.assertEqual(amp.sql_literal(True), "1")

    def test_every_decision_has_a_receipt_hash(self):
        self.assertTrue(all(len(d["receipt_hash"]) == 64 for d in self.rows["decisions"]))
