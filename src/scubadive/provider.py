"""Optional OpenAI-compatible endpoints. No credentials or requests in local mode."""

import base64
import json
import os
from dataclasses import dataclass, field
from threading import Lock
from urllib.parse import urlsplit

import httpx

from .actions import Problem, parse, prompt

OPENAI = "https://api.openai.com/v1"
OLLAMA = "http://127.0.0.1:11434"
LOOPBACK = ("localhost", "127.0.0.1", "::1")


CLIENTS = {}
CLIENTS_LOCK = Lock()


def client(local):
    """Reuse connections between steps. A new TLS handshake per step adds avoidable delay."""
    with CLIENTS_LOCK:
        if local not in CLIENTS:
            # A local screenshot should never be forwarded to a system HTTP proxy.
            CLIENTS[local] = httpx.Client(trust_env=not local)
        return CLIENTS[local]


def request_json(method, url, *, metadata=False, **kwargs):
    parsed = urlsplit(url)
    host = parsed.netloc
    local = parsed.hostname in LOOPBACK
    # Large local models can take minutes to load. Keep the connection timeout short.
    wait = 10 if metadata else (300 if local else 45)
    timeout = httpx.Timeout(45, connect=5 if local else 45, read=wait)
    try:
        response = client(local).request(method, url, timeout=timeout, **kwargs)
        response.raise_for_status()
        return response.json()
    except (httpx.ConnectError, httpx.ConnectTimeout) as e:
        hint = (
            "Open Ollama and check ollama list."
            if local and parsed.port == 11434
            else "Check the server address and port."
        )
        raise Problem(f"Cannot connect to {host}. {hint}") from e
    except httpx.ReadTimeout as e:
        if metadata:
            raise Problem(f"Ollama did not return model information within {wait} seconds.") from e
        raise Problem(
            f"No response from {host} for {wait} seconds. Try a smaller vision model."
        ) from e
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        hint = "Check model and access."
        if local and parsed.port == 11434:
            if code == 404:
                hint = "Check the model name with ollama list and use the /v1 base URL."
            elif code >= 500:
                hint = "Ollama could not complete the request. Check available memory and the Ollama log."
            elif code == 400:
                hint = "Check that the selected Ollama model supports vision."
        raise Problem(f"{host} returned HTTP {code}. {hint}") from e
    except httpx.HTTPError as e:
        raise Problem(
            f"Request to {host} failed ({type(e).__name__}). Check the server log."
        ) from e
    except ValueError as e:
        raise Problem(f"{host} did not return JSON. Check the API base URL.") from e


def ollama_models():
    result = request_json("GET", OLLAMA + "/api/tags", metadata=True)
    if not isinstance(result, dict) or not isinstance(result.get("models"), list):
        raise Problem("Unexpected Ollama model list. Check the server at " + OLLAMA)
    names = [
        entry["name"]
        for entry in result["models"]
        if isinstance(entry, dict)
        and isinstance(entry.get("name"), str)
        and entry["name"]
        and not entry.get("remote_host")
        and not entry.get("remote_model")
        and not entry["name"].endswith((":cloud", "-cloud"))
    ]
    if not names:
        raise Problem("No installed local models found. Download a vision model in Ollama first.")
    return names


def image(jpeg, detail=None):
    url = {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")}
    if detail:
        url["detail"] = detail
    return {"type": "image_url", "image_url": url}


@dataclass(frozen=True)
class Provider:
    url: str
    model: str = ""
    voice: str = ""
    key: str = field(default="", repr=False)
    # A realtime model streams the screen and speech and replaces per-step requests.
    realtime: str = ""

    @classmethod
    def from_env(cls):
        url = os.getenv("SCUBADIVE_BASE_URL", OPENAI).rstrip("/")
        parsed = urlsplit(url)
        local = parsed.hostname in LOOPBACK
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
        realtime = os.getenv("SCUBADIVE_REALTIME_MODEL", "")
        model = os.getenv("SCUBADIVE_MODEL", "") or realtime
        return cls(url, model, os.getenv("SCUBADIVE_VOICE_MODEL", ""), key, realtime)

    @property
    def host(self):
        return urlsplit(self.url).netloc

    @classmethod
    def for_ollama(cls, model):
        info = request_json("POST", OLLAMA + "/api/show", metadata=True, json={"model": model})
        if not isinstance(info, dict) or info.get("remote_host") or info.get("remote_model"):
            raise Problem("Select a locally installed Ollama model.")
        if not isinstance(info.get("capabilities"), list) or "vision" not in info["capabilities"]:
            raise Problem(
                f"Ollama does not report vision support for {model}. Choose a vision model."
            )
        return cls(OLLAMA + "/v1", model=model)

    @property
    def is_ollama(self):
        parsed = urlsplit(self.url)
        return parsed.hostname in LOOPBACK and parsed.port == 11434

    def post(self, path, **kwargs):
        if self.url == OPENAI and not self.key:
            raise Problem("Set OPENAI_API_KEY to use the OpenAI endpoint.")
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        return request_json("POST", self.url + path, headers=headers, **kwargs)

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

    def plan(self, task, mode, jpeg, width, height, history, context=None, before=None):
        """Ask for the next action or short sequence. Context holds corrections, earlier
        tasks in this session and visible elements, when available. `before` is a small
        image of the screen the last step was planned from, so the model sees the change."""
        request = {"task": task, "history": history, **(context or {})}
        content = [{"type": "text", "text": json.dumps(request, ensure_ascii=False)}]
        if before:
            content += [
                {"type": "text", "text": "Before your last step:"},
                image(before, detail="low"),
                {"type": "text", "text": "Now:"},
            ]
        content.append(image(jpeg))
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": prompt(mode, width, height)},
                {"role": "user", "content": content},
            ],
        }
        if self.is_ollama:
            body.update(stream=False, response_format={"type": "json_object"})
            if self.model.lower().startswith("qwen3"):
                body["reasoning_effort"] = "none"
        result = self.post("/chat/completions", json=body)
        try:
            action = json.loads(result["choices"][0]["message"]["content"])
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise Problem("Expected one JSON action from a vision model.") from e
        return parse(action, mode, width, height)
