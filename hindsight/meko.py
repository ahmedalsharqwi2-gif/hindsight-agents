"""Minimal Meko client: MCP over streamable HTTP (JSON-RPC) plus the REST upload flow.

Needs MEKO_API_KEY (mko_tkn_..., Settings > API Keys) and MEKO_DATAPACK_ID.
"""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.request
import urllib.error
import urllib.parse
import uuid

MCP_URL = os.environ.get("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp")
REST = os.environ.get("MEKO_REST_URL", "https://api.mekodata.ai/api/v1")
UA = "hindsight-agents/0.1"


class MekoError(RuntimeError):
    pass


class MekoHTTPError(MekoError):
    """A REST call Meko answered with a non-2xx status. `code` is the HTTP status, `body` the raw body."""

    def __init__(self, method: str, path: str, code: int, body: str):
        self.method, self.path, self.code, self.body = method, path, code, body
        super().__init__(f"REST {method} {path}: {code} {body[:500]}")


class Meko:
    def __init__(self, api_key: str | None = None, datapack_id: str | None = None):
        self.key = api_key or os.environ["MEKO_API_KEY"]
        self.datapack_id = datapack_id or os.environ.get("MEKO_DATAPACK_ID")
        self.session = None
        self._id = 0
        self.calls: list[dict] = []

    # ---- MCP
    def _post(self, payload: dict, want_response=True):
        headers = {
            "Authorization": f"Bearer {self.key}", "User-Agent": UA,
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
        }
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(MCP_URL, data=json.dumps(payload).encode(), headers=headers)
        for attempt in range(5):  # transient gateway errors happen; back off and retry
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    sid = r.headers.get("Mcp-Session-Id")
                    if sid:
                        self.session = sid
                    raw = r.read().decode()
                    ctype = r.headers.get("Content-Type", "")
                break
            except urllib.error.HTTPError as e:
                if e.code in (502, 503, 504) and attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                raise MekoError(f"HTTP {e.code}: {e.read()[:500]!r}")
            except (urllib.error.URLError, TimeoutError):
                if attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                raise
        if not want_response or not raw.strip():
            return None
        if "text/event-stream" in ctype:
            msgs = [json.loads(l[5:].strip()) for l in raw.splitlines() if l.startswith("data:") and l[5:].strip()]
            return msgs[-1] if msgs else None
        return json.loads(raw)

    def connect(self):
        self._id += 1
        r = self._post({"jsonrpc": "2.0", "id": self._id, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "hindsight", "version": "0.1"}}})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, want_response=False)
        return r

    def list_tools(self):
        self._id += 1
        return self._post({"jsonrpc": "2.0", "id": self._id, "method": "tools/list"})

    def call(self, tool: str, **args):
        if self.session is None:
            self.connect()
        if self.datapack_id and "datapack_id" not in args and tool not in ("datapack_list", "datapack_create"):
            args["datapack_id"] = self.datapack_id
        if isinstance(args.get("metadata"), (dict, list)):
            args["metadata"] = json.dumps(args["metadata"])  # Meko takes metadata as a JSON string
        self._id += 1
        t0 = time.time()
        r = self._post({"jsonrpc": "2.0", "id": self._id, "method": "tools/call", "params": {"name": tool, "arguments": args}})
        dt = time.time() - t0
        if r is None or "error" in r:
            raise MekoError(f"{tool}: {r}")
        res = r["result"]
        text = "".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
        try:
            out = json.loads(text)
        except json.JSONDecodeError:
            out = {"text": text}
        if isinstance(out, dict) and out.get("error"):  # e.g. agent_id_mismatch comes back as a normal result
            raise MekoError(f"{tool}: {out.get('error')}: {out.get('detail', '')}")
        if res.get("isError"):
            raise MekoError(f"{tool} isError: {text[:500]}")
        self.calls.append({"tool": tool, "seconds": round(dt, 3)})
        return out

    # ---- REST
    def rest(self, method: str, path: str, body=None):
        req = urllib.request.Request(
            REST + path, method=method, data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.key}", "User-Agent": UA, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise MekoHTTPError(method, path, e.code, e.read().decode("utf-8", "replace"))

    def upload_knowledge(self, filename: str, data: bytes, content_type: str = "text/markdown") -> dict:
        """Ask for an upload URL, POST the bytes to storage, then poll status. See docs: Datapack API."""
        import hashlib
        body = {"filename": filename, "size": len(data), "content_hash": hashlib.sha256(data).hexdigest(), "client": "hindsight"}
        info = self.rest("POST", f"/datapacks/{self.datapack_id}/knowledge-bases/upload-url", body)
        d = info.get("data", info)
        if d.get("already_uploaded"):
            return d
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in d["fields"].items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\nContent-Type: {content_type}\r\n\r\n'.encode() + data + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(d["url"], data=b"".join(parts), headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        urllib.request.urlopen(req, timeout=120).read()
        d["_status_url"] = d.get("status_url")
        return d

    def wait_indexed(self, status_url: str, timeout=300):
        t0 = time.time()
        while time.time() - t0 < timeout:
            req = urllib.request.Request(status_url, headers={"Authorization": f"Bearer {self.key}", "User-Agent": UA})
            s = json.load(urllib.request.urlopen(req, timeout=60))
            s = s.get("data", s)
            if s.get("state") in ("completed", "failed", "abandoned", "oversized"):
                return s
            time.sleep(3)
        raise MekoError("indexing timeout")
