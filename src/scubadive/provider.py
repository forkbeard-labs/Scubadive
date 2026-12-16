"""Optional OpenAI-compatible endpoints. No credentials or requests in local mode."""

import base64
import json
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

from .actions import Problem, prompt, validate

OPENAI = "https://api.openai.com/v1"


@dataclass(frozen=True)
class Provider:
    url: str
    model: str = ""
    voice: str = ""
    key: str = field(default="", repr=False)

    @classmethod
    def from_env(cls):
        url = os.getenv("SCUBADIVE_BASE_URL", OPENAI).rstrip("/")
        parsed = urlsplit(url)
        local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            not parsed.hostname
            or parsed.username is not None
            or parsed.query
            or parsed.fragment
            or (parsed.scheme != "https" and not (local and parsed.scheme == "http"))
        ):
            raise Problem(
                "Use an HTTPS base URL or HTTP on localhost, without credentials or query."
            )
        key = os.getenv("SCUBADIVE_API_KEY", "")
        if url == OPENAI:
            key = key or os.getenv("OPENAI_API_KEY", "")
        return cls(
            url, os.getenv("SCUBADIVE_MODEL", ""), os.getenv("SCUBADIVE_VOICE_MODEL", ""), key
        )

    @property
    def host(self):
        return urlsplit(self.url).netloc

    def post(self, path, **kwargs):
        if self.url == OPENAI and not self.key:
            raise Problem("Set OPENAI_API_KEY to use the OpenAI endpoint.")
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        try:
            response = httpx.post(self.url + path, headers=headers, timeout=45, **kwargs)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            raise Problem(
                f"{self.host} returned HTTP {e.response.status_code}. Check model and access."
            ) from e
        except (httpx.HTTPError, ValueError) as e:
            raise Problem(f"Could not get a valid response from {self.host}.") from e

    def transcribe(self, wav):
        if not self.voice:
            raise Problem("Set SCUBADIVE_VOICE_MODEL to enable the microphone.")
        result = self.post(
            "/audio/transcriptions",
            data={"model": self.voice},
            files={"file": ("speech.wav", wav, "audio/wav")},
        )
        if not isinstance(result, dict) or not isinstance(result.get("text"), str):
            raise Problem("No transcript received.")
        text = " ".join(result["text"].split())
        if not 0 < len(text) <= 500:
            raise Problem("Try a shorter, clear recording.")
        return text

    def plan(self, task, mode, jpeg, width, height, history):
        content = [
            {"type": "text", "text": json.dumps({"task": task, "history": history})},
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
                },
            },
        ]
        result = self.post(
            "/chat/completions",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": prompt(mode, width, height)},
                    {"role": "user", "content": content},
                ],
            },
        )
        try:
            action = json.loads(result["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise Problem("Expected one JSON action from a vision model.") from e
        return validate(action, mode, width, height)
