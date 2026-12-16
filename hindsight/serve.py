"""The judge path: a local web app over a recorded trace, no keys, no model calls.

    python3 -m hindsight.serve --trace docs/results/trace-MEKO.jsonl
    -> http://127.0.0.1:8765

Routes
    /                       decision list, filterable by condition
    /r/<run_id>             one decision receipt, laid out to be read in two minutes
    /r/<run_id>.json        the same receipt as JSON, with its hash
    /t/<run_id>             the raw recorded steps behind that receipt
    /audit                  the audit report for a whole condition
    /integrity              hash-chain verification of the trace file
    /api/decisions          JSON list of decisions

Everything here reads the trace on disk. The app never writes to it, never calls
Meko and never calls a model, so a judge can run it offline and get the same
numbers the submission quotes.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import blackbox, receipt
from .chain import verify as verify_chain

CSS = """
:root{--ink:#12161c;--muted:#5c6672;--line:#e3e7ec;--ok:#0f7b4f;--bad:#b3261e;--warn:#8a5a00;--bg:#fbfcfd}
*{box-sizing:border-box}
body{margin:0;font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg)}
header{padding:18px 28px;border-bottom:1px solid var(--line);display:flex;gap:18px;align-items:baseline;flex-wrap:wrap}
header a{color:var(--ink);text-decoration:none;font-weight:600}
header .sub{color:var(--muted);font-weight:400;font-size:14px}
main{max-width:1040px;margin:0 auto;padding:28px}
h1{font-size:26px;margin:0 0 6px}
h2{font-size:18px;margin:28px 0 10px}
.muted{color:var(--muted)}
.tag{display:inline-block;font-size:12px;padding:2px 8px;border:1px solid var(--line);border-radius:999px;color:var(--muted)}
.badge{display:inline-block;font-size:13px;padding:2px 9px;border-radius:999px;color:#fff}
.ok{background:var(--ok)}.bad{background:var(--bad)}.warn{background:var(--warn)}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:8px;overflow:hidden}
th,td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);font-size:14px;vertical-align:top}
th{background:#f4f6f8;font-weight:600}
tr:last-child td{border-bottom:0}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:14px 0}
.step{border-left:3px solid var(--line);padding-left:14px;margin:18px 0}
.step.policy{border-color:#6b7cff}.step.intake{border-color:#9aa4b2}.step.approver{border-color:#0f7b4f}
.kv{display:grid;grid-template-columns:170px 1fr;gap:4px 12px;font-size:14px;margin:8px 0}
.kv div:nth-child(odd){color:var(--muted)}
pre{background:#0f1319;color:#e7edf3;padding:14px;border-radius:8px;overflow:auto;font-size:13px}
code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.exc{color:var(--muted);font-size:13px}
.big{font-size:20px;font-weight:600}
a.row{color:var(--ink);text-decoration:none}
a.row:hover{text-decoration:underline}
form{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}
input,select{padding:8px 10px;border:1px solid var(--line);border-radius:8px;font-size:14px;background:#fff}
button{padding:8px 14px;border:0;border-radius:8px;background:var(--ink);color:#fff;font-size:14px;cursor:pointer}
"""


def e(value) -> str:
    return html.escape("" if value is None else str(value))


def fmt(value) -> str:
    """Show a recorded value the way a reader expects it: no JSON quotes on scalars."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return ", ".join(fmt(v) for v in value) if value else "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


class Store:
    """Loaded trace plus the chain verdict, computed once per process."""

    def __init__(self, trace_path: str):
        self.path = trace_path
        self.reload()

    def reload(self):
        self.runs = blackbox.load(self.path)
        try:
            v = verify_chain(self.path)
            self.integrity = {
                "chain_ok": bool(v.get("ok")),
                "lines_verified": v.get("lines"),
                "head": v.get("head"),
                "checked_at": None,
            }
        except Exception as exc:  # a broken file is a finding, not a crash
            self.integrity = {"chain_ok": False, "lines_verified": 0, "head": None, "error": str(exc)}

    def receipt(self, run_id: str) -> dict | None:
        run = self.runs.get(run_id)
        if not run or not run.get("run"):
            return None
        return receipt.build(run_id, run, self.integrity)

    def conditions(self) -> list[str]:
        return sorted({r["run"]["condition"] for r in self.runs.values() if r.get("run")})


def page(title: str, body: str, sub: str = "") -> bytes:
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{e(title)}</title><style>{CSS}</style></head><body>"
        "<header><a href='/'>Hindsight Agents</a>"
        "<span class='sub'>decision receipts, built only from the recorded trace</span>"
        "<a class='sub' href='/audit'>audit report</a><a class='sub' href='/integrity'>trace integrity</a></header>"
        f"<main><h1>{e(title)}</h1>{f'<p class=muted>{e(sub)}</p>' if sub else ''}{body}</main>"
        "</body></html>"
    ).encode()


def index_page(store: Store, condition: str = "", q: str = "") -> bytes:
    rows = []
    for run_id, run in store.runs.items():
        rec, res = run.get("run"), run.get("result")
        if not rec or not res:
            continue
        if condition and rec.get("condition") != condition:
            continue
        text = f"{rec.get('text','')} {run_id} {rec.get('case_id','')}"
        if q and q.lower() not in text.lower():
            continue
        ok = res.get("correct")
        badge = "<span class='badge ok'>right</span>" if ok else "<span class='badge bad'>wrong</span>"
        rows.append(
            "<tr>"
            f"<td><a class='row' href='/r/{e(run_id)}'>{e(run_id)}</a></td>"
            f"<td style='white-space:nowrap'>{e(rec.get('case_id'))}</td><td>{e(rec.get('condition'))}</td>"
            f"<td>{badge}</td><td>{e(res.get('total_tokens'))}</td>"
            f"<td class='exc'>{e(receipt._excerpt(rec.get('text'), 90))}</td></tr>"
        )
    options = "".join(
        f"<option value='{e(c)}'{' selected' if c == condition else ''}>{e(c)}</option>"
        for c in store.conditions()
    )
    body = (
        f"<p class=muted>{len(store.runs)} recorded runs. Pick one to read its receipt.</p>"
        "<form method=get action='/'><select name=condition><option value=''>all conditions</option>"
        f"{options}</select><input name=q value='{e(q)}' placeholder='search request, case id, run id'>"
        "<button type=submit>Filter</button></form>"
        "<table><thead><tr><th>run</th><th>case</th><th>condition</th><th>audit</th><th>tokens</th><th>request</th></tr></thead>"
        f"<tbody>{''.join(rows[:400])}</tbody></table>"
    )
    return page("Decisions", body, "Every decision the agents made, with its receipt.")


def receipt_body(store: Store, run_id: str, raw_inline: bool = False) -> str | None:
    """The receipt itself, without the site chrome. Used by the live app and the static export."""
    r = store.receipt(run_id)
    if r is None:
        return None
    d = r["decision"]
    integ = r.get("integrity") or {}
    verdict = (
        "<span class='badge ok'>matches the audit rule</span>"
        if d["matches_audit"]
        else "<span class='badge bad'>does not match the audit rule</span>"
    )
    chain = (
        f"<span class='badge ok'>hash chain ok</span> over {e(integ.get('lines_verified'))} lines"
        if integ.get("chain_ok")
        else "<span class='badge bad'>hash chain broken</span>"
    )
    steps_html = []
    for s in r["steps"]:
        got = "".join(
            "<tr>"
            f"<td>{e(it['source'])}</td><td><code>{e(it['id'])}</code></td>"
            f"<td>{e('' if it['score'] is None else round(float(it['score']), 3))}</td>"
            f"<td class='exc'>{e(it['excerpt'])}</td></tr>"
            for it in s["retrieved"]
        ) or "<tr><td colspan=4 class=exc>nothing retrieved</td></tr>"
        outcome = "".join(
            f"<div>{e(k)}</div><div>{e(fmt(v))}</div>"
            for k, v in s["outcome"].items()
        ) or "<div class=exc>no structured output</div><div></div>"
        steps_html.append(
            f"<div class='step {e(s['agent'])}'>"
            f"<h2>{s['n']}. {e(s['agent'])} agent</h2>"
            f"<div class='kv'><div>asked</div><div>{e(s['asked'])}</div>{outcome}"
            f"<div>cost</div><div>{e(s['tokens']['input'])} in / {e(s['tokens']['output'])} out"
            f" &middot; {e(s['tokens']['model'])}</div></div>"
            f"<table><thead><tr><th>source</th><th>id</th><th>score</th><th>what it read</th></tr></thead>"
            f"<tbody>{got}</tbody></table></div>"
        )
    body = (
        f"<div class='card'><div class=big>{e(d['final'])}</div>"
        f"<div class='kv'><div>request</div><div>{e(r['request'])}</div>"
        f"<div>audit says</div><div>{e(d['audit_says'])} &nbsp; {verdict}</div>"
        f"<div>cost</div><div>{e(r['cost']['total_tokens'])} tokens over {e(r['cost']['llm_calls'])} model calls</div>"
        f"<div>trace</div><div>{chain}</div>"
        f"<div>receipt hash</div><div><code>{e(r['receipt_hash'])}</code></div>"
        f"<div>links</div><div>"
        + ("<a href='#raw'>raw recorded steps</a> &middot; " if raw_inline else f"<a href='/t/{e(run_id)}'>raw recorded steps</a> &middot; ")
        + f"<a href='/r/{e(run_id)}.json'>receipt JSON</a></div></div></div>"
        f"{''.join(steps_html)}"
        "<p class=exc>Built only from the recorded trace; no model call. The receipt hash covers this page's "
        "facts, and the trace chain covers the file it came from. Neither is a signature: see /integrity.</p>"
    )
    if raw_inline:
        body += f"<h2 id=raw>Raw recorded steps</h2><pre>{e(json.dumps([{k: s.get(k) for k in ('step','agent','query','usage')} for s in (store.runs[run_id].get('steps') or [])], indent=2, ensure_ascii=False))}</pre>"
        body += f"<h2>Result record</h2><pre>{e(json.dumps(store.runs[run_id].get('result'), indent=2, ensure_ascii=False))}</pre>"
    return body


def receipt_page(store: Store, run_id: str) -> bytes | None:
    body = receipt_body(store, run_id)
    if body is None:
        return None
    r = store.receipt(run_id)
    return page(f"Receipt {run_id}", body, f"condition {r.get('condition')} · case {r.get('case_id')} · recorded {r.get('recorded_at')}")


def raw_page(store: Store, run_id: str) -> bytes | None:
    run = store.runs.get(run_id)
    if not run:
        return None
    rows = []
    for s in run.get("steps") or []:
        rows.append(
            "<tr>"
            f"<td>{e(s.get('step'))}</td><td>{e(s.get('agent'))}</td>"
            f"<td class='exc'>{e(receipt._excerpt(s.get('query'), 200))}</td>"
            f"<td>{e(len(s.get('context') or []))}</td>"
            f"<td><code>{e(json.dumps(s.get('output'), ensure_ascii=False)[:400])}</code></td>"
            f"<td>{e((s.get('usage') or {}).get('total_tokens'))}</td></tr>"
        )
    body = (
        f"<p class=muted>Request: {e((run.get('run') or {}).get('text'))}</p>"
        "<table><thead><tr><th>#</th><th>agent</th><th>query</th><th>context items</th><th>output</th><th>tokens</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        f"<h2>Result record</h2><pre>{e(json.dumps(run.get('result'), indent=2, ensure_ascii=False))}</pre>"
    )
    return page(f"Trace {run_id}", body, "Exactly what the recorder wrote, before any summarising.")


def audit_page(store: Store, condition: str) -> bytes:
    picked = [
        (rid, run, None)
        for rid, run in store.runs.items()
        if run.get("result") and (not condition or (run.get("run") or {}).get("condition") == condition)
    ]
    picked.sort(key=lambda t: t[0])
    # blackbox.to_html emits its own document, so it is served as-is with a way back.
    inner = blackbox.to_html(picked, f"Audit report — {condition or 'all conditions'} ({len(picked)} decisions)")
    nav = ("<div style=\"font:14px -apple-system,Segoe UI,sans-serif;max-width:920px;margin:1rem auto -1rem;"
           "padding:0 16px\"><a href='/'>back to decisions</a> &middot; <a href='/integrity'>trace integrity</a></div>")
    return (nav + inner).encode()


def integrity_page(store: Store) -> bytes:
    integ = store.integrity
    ok = integ.get("chain_ok")
    body = (
        f"<div class=card><div class=big>{'Chain verified' if ok else 'Chain NOT verified'}</div>"
        f"<div class=kv><div>file</div><div><code>{e(store.path)}</code></div>"
        f"<div>lines verified</div><div>{e(integ.get('lines_verified'))}</div>"
        f"<div>head</div><div><code>{e(integ.get('head'))}</code></div>"
        f"{'<div>error</div><div>' + e(integ.get('error')) + '</div>' if integ.get('error') else ''}</div></div>"
        "<p class=exc>What this proves: the file you have is the file that was written, line for line, unless someone "
        "rebuilt the whole chain. What it does not prove: that the run happened. There is no signing key and the head "
        "sits in this same repository.</p>"
    )
    return page("Trace integrity", body, "Every line carries the hash of the line before it.")


def make_handler(store: Store):
    class Handler(BaseHTTPRequestHandler):
        server_version = "hindsight-serve"

        def _send(self, payload: bytes, status: int = 200, ctype: str = "text/html; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):  # noqa: N802
            parsed = urlparse(self.path)
            path, qs = parsed.path, parse_qs(parsed.query)
            if path == "/":
                self._send(index_page(store, qs.get("condition", [""])[0], qs.get("q", [""])[0]))
            elif path.startswith("/r/"):
                rid = path[3:]
                if rid.endswith(".json"):
                    body = store.receipt(rid[: -len(".json")])
                    if body is None:
                        self._send(page("Not found", "<p>No such run.</p>"), 404)
                    else:
                        self._send(receipt.dumps(body).encode(), ctype="application/json; charset=utf-8")
                else:
                    out = receipt_page(store, rid)
                    self._send(out if out is not None else page("Not found", "<p>No such run.</p>"),
                               200 if out is not None else 404)
            elif path.startswith("/t/"):
                out = raw_page(store, path[3:])
                self._send(out if out is not None else page("Not found", "<p>No such run.</p>"),
                           200 if out is not None else 404)
            elif path == "/audit":
                self._send(audit_page(store, qs.get("condition", [""])[0]))
            elif path == "/integrity":
                self._send(integrity_page(store))
            elif path == "/api/decisions":
                items = []
                for rid, run in store.runs.items():
                    rec, res = run.get("run"), run.get("result")
                    if not rec or not res:
                        continue
                    items.append({
                        "run_id": rid, "case_id": rec.get("case_id"), "condition": rec.get("condition"),
                        "final": res.get("final"), "audit_says": res.get("truth"),
                        "matches_audit": res.get("correct"), "total_tokens": res.get("total_tokens"),
                    })
                self._send(json.dumps(items, indent=2).encode(), ctype="application/json; charset=utf-8")
            else:
                self._send(page("Not found", "<p>No such page.</p>"), 404)

        def log_message(self, fmt, *args):
            if os.environ.get("HINDSIGHT_SERVE_VERBOSE"):
                super().log_message(fmt, *args)

    return Handler


def serve(trace_path: str, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = False) -> None:
    store = Store(trace_path)
    httpd = ThreadingHTTPServer((host, port), make_handler(store))
    url = f"http://{host}:{port}/"
    print(f"hindsight serve: {len(store.runs)} runs from {trace_path}")
    print(f"open {url}")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trace", default="docs/results/trace-MEKO.jsonl")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the browser")
    a = ap.parse_args()
    serve(a.trace, a.host, a.port, a.open)


if __name__ == "__main__":
    main()
