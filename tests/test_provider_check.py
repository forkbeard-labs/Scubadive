"""The provider check tool against local stand-ins for real endpoints."""

import importlib.util
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

from scubadive.provider import Provider

spec = importlib.util.spec_from_file_location(
    "provider_check", Path(__file__).parents[1] / "tools" / "provider_check.py"
)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


@pytest.mark.parametrize(("x", "y", "expected"), [(1130, 636, True), (300, 300, False)])
def test_vision_check(app, x, y, expected):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            step = {"kind": "click", "message": "Save", "x": x, "y": y}
            self.send_response(200)
            self.end_headers()
            body = {"choices": [{"message": {"content": json.dumps(step)}}]}
            self.wfile.write(json.dumps(body).encode())

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            provider = Provider(f"http://127.0.0.1:{server.server_port}/v1", "vision")
            assert check.check_vision(provider, check.screen()) is expected
        finally:
            server.shutdown()


def test_live_check(app):
    from test_realtime import Server, answer, call

    server = Server(
        [
            call("c1", [{"kind": "click", "message": "Save", "x": 1130, "y": 636}]),
            answer("Saved."),
        ]
    )
    try:
        provider = Provider(f"http://127.0.0.1:{server.port}/v1", "live", realtime="live")
        assert check.check_live(provider, check.screen(), app, seconds=15)
        kinds = server.kinds()
        assert kinds.count("response.create") == 2 and "function_call_output" in kinds
    finally:
        server.close()
