import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from scubadive.actions import Problem
from scubadive.provider import Provider


def test_key_scoping(monkeypatch):
    monkeypatch.delenv("SCUBADIVE_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    monkeypatch.setenv("SCUBADIVE_BASE_URL", "https://example.com/v1/")
    assert not Provider.from_env().key
    monkeypatch.setenv("SCUBADIVE_BASE_URL", "http://example.com/v1")
    with pytest.raises(Problem):
        Provider.from_env()


def test_mock_vision_and_speech():
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.end_headers()
            step = {"kind": "click", "message": "Select", "x": 5, "y": 8}
            body = {"choices": [{"message": {"content": json.dumps(step)}}], "text": "Click File"}
            self.wfile.write(json.dumps(body).encode())

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            p = Provider(f"http://127.0.0.1:{server.server_port}/v1", "vision", "speech")
            assert p.transcribe(b"testaudio") == "Click File"
            assert p.plan("File", "control", b"pic", 10, 10, [])[0].x == 5
            p.plan("File", "control", b"pic", 10, 10, [], {"corrections": ["Use the other one"]})
            p.plan("File", "control", b"now", 10, 10, [{"kind": "wait"}], None, b"was")
            with pytest.raises(Problem, match="Guide"):
                p.plan("File", "guide", b"pic", 10, 10, [])
        finally:
            server.shutdown()
            thread.join()
    assert requests[0][0] == "/v1/audio/transcriptions"
    assert b"testaudio" in requests[0][1]
    assert requests[1][0] == "/v1/chat/completions"
    content = json.loads(requests[1][1])["messages"][1]["content"]
    assert content[1]["image_url"]["url"] == "data:image/jpeg;base64,cGlj"
    assert json.loads(content[0]["text"]) == {"task": "File", "history": []}
    corrected = json.loads(json.loads(requests[2][1])["messages"][1]["content"][0]["text"])
    assert corrected["corrections"] == ["Use the other one"]
    compared = json.loads(requests[3][1])["messages"][1]["content"]
    images = [part["image_url"] for part in compared if part["type"] == "image_url"]
    assert [i["url"] for i in images] == [
        "data:image/jpeg;base64,d2Fz",
        "data:image/jpeg;base64,bm93",
    ]
    assert images[0]["detail"] == "low" and "detail" not in images[1]


def test_ollama_discovery_and_vision_request(monkeypatch):
    import httpx

    from scubadive.provider import OLLAMA, ollama_models

    model = "qwen3.8:27b"

    def request(self, method, url, **kwargs):
        assert self.trust_env is False
        assert kwargs["timeout"].connect == 5
        if url == OLLAMA + "/api/tags":
            assert method == "GET"
            body = {
                "models": [
                    {"name": model},
                    {"name": "other:cloud"},
                    {"name": "remote", "remote_host": "example.org"},
                ]
            }
        elif url == OLLAMA + "/api/show":
            assert kwargs["json"] == {"model": model}
            body = {"capabilities": ["vision", "thinking"]}
        else:
            assert url == OLLAMA + "/v1/chat/completions"
            assert kwargs["timeout"].read == 300
            assert not kwargs["headers"]
            payload = kwargs["json"]
            assert payload["model"] == model
            assert payload["response_format"] == {"type": "json_object"}
            assert payload["reasoning_effort"] == "none"
            assert payload["stream"] is False
            body = {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"kind": "point", "message": "Here", "x": 0, "y": 0}
                            )
                        }
                    }
                ]
            }
        return httpx.Response(200, request=httpx.Request(method, url), json=body)

    monkeypatch.setattr(httpx.Client, "request", request)
    assert ollama_models() == [model]
    p = Provider.for_ollama(model)
    assert p.plan("Show File", "guide", b"img", 100, 100, [])[0].kind == "point"


def test_ollama_rejects_text_only_model(monkeypatch):
    monkeypatch.setattr(
        "scubadive.provider.request_json", lambda *a, **kw: {"capabilities": ["completion"]}
    )
    with pytest.raises(Problem, match="vision"):
        Provider.for_ollama("text")


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ("ConnectError", "Cannot connect"),
        ("ReadTimeout", "300 seconds"),
        ("RemoteProtocolError", "RemoteProtocolError"),
        (404, "ollama list"),
        (500, "memory"),
        (200, "did not return JSON"),
    ],
)
def test_local_failure_messages(monkeypatch, failure, message):
    import httpx

    def request(self, method, url, **kwargs):
        if isinstance(failure, str):
            raise getattr(httpx, failure)("private data")
        return httpx.Response(failure, request=httpx.Request(method, url), text="private data")

    monkeypatch.setattr(httpx.Client, "request", request)
    p = Provider("http://localhost:11434/v1", "qwen3.8:27b")
    with pytest.raises(Problem, match=message) as e:
        p.plan("Show File", "guide", b"img", 100, 100, [])
    assert "private data" not in str(e.value)
