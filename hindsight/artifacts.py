"""The rule card as a Meko artifact: stored once, read back byte for byte.

Meko keeps three kinds of thing in a datapack: memories, knowledge-base files (indexed,
then found by search) and artifacts (files kept whole, content addressed by SHA-256, never
indexed). The rule card has to come back exactly as written, so it belongs in artifacts:
a search decides what you get, an artifact does not. See Meko docs, Datapack API, "Store
an artifact".

Every fetch records the hash it asked for and the hash of the bytes that came back, so a
reader can check the text the agents used against the bytes in the datapack.
"""
from __future__ import annotations

import base64
import hashlib

from .meko import MekoHTTPError

DEFAULT_CONTENT_TYPE = "text/markdown"


class ArtifactError(RuntimeError):
    pass


def _data(reply):
    if not isinstance(reply, dict):
        raise ArtifactError(f"unexpected reply: {reply!r}")
    d = reply.get("data", reply)
    if not isinstance(d, dict):
        raise ArtifactError(f"unexpected reply: {reply!r}")
    return d


def put(meko, data: bytes, filename: str, content_type: str = DEFAULT_CONTENT_TYPE,
        datapack_id: str | None = None) -> dict:
    """Store bytes in the datapack's artifact store. Returns the record, including `content_hash`."""
    body = {
        "filename": filename,
        "content_type": content_type,
        "content_base64": base64.b64encode(data).decode("ascii"),
    }
    return _data(meko.rest("POST", f"/datapacks/{datapack_id or meko.datapack_id}/artifacts", body))


def get(meko, content_hash: str, datapack_id: str | None = None) -> dict:
    """Fetch the record for one hash. Raises MekoHTTPError(404) when this datapack has no such artifact."""
    return _data(meko.rest("GET", f"/datapacks/{datapack_id or meko.datapack_id}/artifacts/{content_hash}"))


def delete(meko, content_hash: str, datapack_id: str | None = None) -> dict:
    return _data(meko.rest("DELETE", f"/datapacks/{datapack_id or meko.datapack_id}/artifacts/{content_hash}"))


def bytes_of(record: dict) -> bytes:
    """The file's bytes. Meko returns small files inline (`db`) and large ones in `content_base64_large` (`s3`)."""
    b64 = record.get("content_base64") or record.get("content_base64_large")
    if not b64:
        raise ArtifactError(f"no content in artifact record: {sorted(record)}")
    return base64.b64decode(b64)


def fetch_text(meko, content_hash: str, datapack_id: str | None = None) -> str:
    return bytes_of(get(meko, content_hash, datapack_id)).decode("utf-8")


def roundtrip(meko, path: str, filename: str | None = None, datapack_id: str | None = None) -> dict:
    """Store a local file as an artifact and read it back. Records whether the bytes survived unchanged."""
    raw = open(path, "rb").read()
    want = hashlib.sha256(raw).hexdigest()
    stored = put(meko, raw, filename or path.rsplit("/", 1)[-1], datapack_id=datapack_id)
    back = get(meko, stored["content_hash"], datapack_id=datapack_id)
    got = bytes_of(back)
    return {
        "path": path,
        "filename": stored.get("filename"),
        "content_hash": stored["content_hash"],
        "sha256_local": want,
        "sha256_artifact": hashlib.sha256(got).hexdigest(),
        "identical": got == raw,
        "size_bytes": len(got),
        "stored_in": stored.get("stored_in"),
        "datapack_id": datapack_id or meko.datapack_id,
    }


def missing_in(meko, content_hash: str, datapack_id: str) -> dict:
    """Ask a different datapack for the same hash. A datapack only serves its own artifacts."""
    try:
        rec = get(meko, content_hash, datapack_id=datapack_id)
        return {"datapack_id": datapack_id, "found": True, "size_bytes": rec.get("size_bytes")}
    except MekoHTTPError as e:
        return {"datapack_id": datapack_id, "found": False, "status": e.code, "body": e.body[:300]}


class ArtifactCard:
    """Context provider that serves the rule card from a Meko artifact instead of a local file.

    The pipeline asks for context per agent; this returns the artifact's text for the policy and
    approver steps and nothing for intake, which only parses the request. If the fetch fails the
    agents run with no rules and the run records that, rather than falling back to the local file.
    """

    name = "meko-artifact-card"

    def __init__(self, meko, content_hash: str, datapack_id: str | None = None):
        self.meko, self.content_hash, self.datapack_id = meko, content_hash, datapack_id
        self._text: str | None = None
        self.fetches: list[dict] = []

    # the pipeline calls pop_usage() when it exists; this provider makes no model calls
    def pop_usage(self) -> dict:
        return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "calls": 0}

    def start_case(self, case_id: str) -> None:
        self._text = None  # fetch once per decision, so each case records its own fetch

    def _fetch(self) -> str:
        try:
            rec = get(self.meko, self.content_hash, datapack_id=self.datapack_id)
            text = bytes_of(rec).decode("utf-8")
            self.fetches.append({"content_hash": self.content_hash, "chars": len(text), "ok": True,
                                 "sha256": hashlib.sha256(text.encode()).hexdigest()})
            return text
        except MekoHTTPError as e:
            self.fetches.append({"content_hash": self.content_hash, "chars": 0, "ok": False,
                                 "status": e.code, "body": e.body[:200]})
            return ""

    def get(self, query: str, agent: str, conv_id=None, fields=None):
        if agent == "intake":
            return []
        if self._text is None:
            self._text = self._fetch()
        if not self._text:
            return []
        return [{"source": "meko_artifact", "id": self.content_hash[:12], "score": None, "text": self._text}]
