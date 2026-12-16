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
            assert p.plan("File", "control", b"pic", 10, 10, []).x == 5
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
