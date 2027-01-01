"""Checkpoint a run into Meko, then resume it from Meko after a failure.

Meko has no separate checkpoint API. A checkpoint is a memory: `memory_add` writes it and
`memory_get_by_id` reads it back by id, which is the mechanism the Meko docs describe as
"retrieve your last checkpoint from Meko and resume from there". The datapack holds the
state; the only thing kept locally is the id of the memory that holds it.

A resumed run does not re-derive the steps that already finished. It restores them from the
checkpoint, marks them in the trace as restored (with the memory id they came from), and
executes only the steps that were still missing. That is the point of the demo: the trace
after a resume is complete and verifiable, and the token count shows what was not paid twice.
"""
from __future__ import annotations

import json
import os

KIND = "checkpoint"


class CheckpointError(RuntimeError):
    pass


def _memory_id(reply) -> str:
    """Meko's memory_add reply has moved between shapes; accept the documented ones."""
    for d in (reply, (reply or {}).get("data") if isinstance(reply, dict) else None):
        if not isinstance(d, dict):
            continue
        for k in ("memory_id", "id"):
            if d.get(k):
                return str(d[k])
        for k in ("memory", "memories", "items", "results"):
            v = d.get(k)
            if isinstance(v, list) and v and isinstance(v[0], dict):
                for kk in ("memory_id", "id"):
                    if v[0].get(kk):
                        return str(v[0][kk])
            if isinstance(v, dict):
                for kk in ("memory_id", "id"):
                    if v.get(kk):
                        return str(v[kk])
    raise CheckpointError(f"no memory id in reply: {json.dumps(reply)[:300]}")


def _memory_text(reply) -> str:
    for d in (reply, (reply or {}).get("data") if isinstance(reply, dict) else None):
        if not isinstance(d, dict):
            continue
        for k in ("text", "memory", "content"):
            v = d.get(k)
            if isinstance(v, str) and v:
                return v
            if isinstance(v, dict) and isinstance(v.get("text"), str):
                return v["text"]
        for k in ("memory", "memories", "items", "results"):
            v = d.get(k)
            if isinstance(v, list) and v and isinstance(v[0], dict):
                for kk in ("text", "memory", "content"):
                    if isinstance(v[0].get(kk), str):
                        return v[0][kk]
    raise CheckpointError(f"no memory text in reply: {json.dumps(reply)[:300]}")


class Checkpointer:
    """Writes one memory per completed step and reads the newest one back."""

    def __init__(self, meko, run_id: str, agent_id: str = "pipeline", out_dir: str | None = None):
        self.meko, self.run_id, self.agent_id = meko, run_id, agent_id
        self.dir = out_dir or os.path.join(os.getcwd(), "runs", "checkpoints")
        self.saved: list[dict] = []

    @property
    def pointer_path(self) -> str:
        return os.path.join(self.dir, f"{self.run_id}.json")

    def save(self, step: int, state: dict) -> dict:
        state = dict(state, run_id=self.run_id, step=step)
        reply = self.meko.call(
            "memory_add",
            text=json.dumps(state, default=str),
            agent_id=self.agent_id,
            run_id=self.run_id,
            metadata={"kind": KIND, "run_id": self.run_id, "step": step, "case_id": state.get("case_id")},
        )
        mid = _memory_id(reply)
        os.makedirs(self.dir, exist_ok=True)
        with open(self.pointer_path, "w") as fh:
            json.dump({"run_id": self.run_id, "step": step, "memory_id": mid}, fh, indent=0)
        self.saved.append({"step": step, "memory_id": mid})
        return {"step": step, "memory_id": mid}

    def load(self) -> tuple[dict, str]:
        """The newest checkpoint for this run: (state, memory_id). Reads Meko, not a local copy."""
        if not os.path.exists(self.pointer_path):
            raise CheckpointError(f"no checkpoint pointer at {self.pointer_path}")
        pointer = json.load(open(self.pointer_path))
        reply = self.meko.call("memory_get_by_id", memory_id=pointer["memory_id"], agent_id=self.agent_id)
        return json.loads(_memory_text(reply)), pointer["memory_id"]
