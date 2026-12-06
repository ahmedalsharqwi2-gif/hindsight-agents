"""Gemini client with key rotation. Every call returns the real usageMetadata counts."""
from __future__ import annotations

import glob
import json
import os
import re
import time
import urllib.error
import urllib.request

MODEL = os.environ.get("HINDSIGHT_MODEL", "gemini-3.5-flash-lite")
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"


def load_keys() -> list[str]:
    keys = [k.strip() for k in os.environ.get("GEMINI_API_KEYS", "").split(",") if k.strip()]
    if not keys:
        for p in sorted(glob.glob(os.path.expanduser("~/.vault/gemini-api-key*/password"))):
            keys.append(open(p).read().strip())
    if not keys:
        raise RuntimeError("Set GEMINI_API_KEYS=key1,key2 (free keys from aistudio.google.com)")
    return keys


class LLM:
    def __init__(self, model: str = MODEL):
        self.model = model
        self.keys = load_keys()
        self.i = 0
        self.log: list[dict] = []

    def generate_json(self, system: str, prompt: str, max_retries: int = 8) -> tuple[dict, dict]:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        last = ""
        for attempt in range(max_retries):
            key = self.keys[self.i % len(self.keys)]
            req = urllib.request.Request(
                API.format(model=self.model, key=key), data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    d = json.load(r)
                cand = d.get("candidates", [{}])[0]
                text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
                u = d.get("usageMetadata", {})
                usage = {
                    "input_tokens": u.get("promptTokenCount", 0),
                    "output_tokens": u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0),
                    "total_tokens": u.get("totalTokenCount", 0),
                    "model": self.model,
                }
                text = re.sub(r"^```(?:json)?|```$", "", text.strip()).strip()
                out = json.loads(text)
                self.log.append(usage)
                return out, usage
            except urllib.error.HTTPError as e:
                last = f"HTTP {e.code}"
                if e.code in (429, 500, 503):
                    self.i += 1
                    time.sleep(min(2 ** attempt, 20))
                    continue
                raise RuntimeError(f"{last}: {e.read()[:300]!r}")
            except (json.JSONDecodeError, TimeoutError, urllib.error.URLError) as e:
                last = repr(e)
                time.sleep(2)
        raise RuntimeError(f"LLM failed after retries: {last}")
