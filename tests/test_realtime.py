"""The live session against a local stand-in for a realtime WebSocket server."""

import json
import time
from threading import Thread
from unittest.mock import Mock

import pytest
from PySide6.QtGui import QImage

from scubadive.actions import Problem
from scubadive.desktop import Frame
from scubadive.realtime import Live, actions, url


class Server:
    """Answers response.create with scripted events and records everything received."""

    def __init__(self, script):
        from websockets.sync.server import serve

        self.script = list(script)
        self.received = []
        self.headers = None
        self.server = serve(self.handle, "127.0.0.1", 0, max_size=None)
        self.port = self.server.socket.getsockname()[1]
        Thread(target=self.server.serve_forever, daemon=True).start()

    def handle(self, socket):
        self.headers = socket.request.headers
        for message in socket:
            event = json.loads(message)
            self.received.append(event)
            if event["type"] == "response.create" and self.script:
                for reply in self.script.pop(0):
                    socket.send(json.dumps(reply))

    def kinds(self):
        return [
            e["type"] if e["type"] != "conversation.item.create" else e["item"]["type"]
            for e in self.received
        ]

    def close(self):
        self.server.shutdown()


def until(app, condition, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return False


def call(call_id, steps):
    arguments = json.dumps({"steps": steps})
    return [
        {
            "type": "response.function_call_arguments.done",
            "call_id": call_id,
            "name": "computer",
            "arguments": arguments,
        },
        {"type": "response.done", "response": {"output": []}},
    ]


def answer(text):
    return [
        {"type": "response.output_audio.delta", "delta": "AAAA"},
        {"type": "response.output_audio_transcript.done", "transcript": text},
        {"type": "response.done", "response": {"output": []}},
    ]


def test_address_and_action_validation():
    assert url("https://api.openai.com/v1", "gpt-realtime") == (
        "wss://api.openai.com/v1/realtime?model=gpt-realtime"
    )
    assert url("http://127.0.0.1:8080/v1", "m").startswith("ws://127.0.0.1:8080/v1/realtime")
    step = {"kind": "click", "message": "Open", "x": 3, "y": 4, "text": None}
    (click,) = actions(json.dumps({"steps": [step]}), "control", 10, 10)
    assert (click.x, click.y) == (3, 4)
    with pytest.raises(Problem):
        actions(
            '{"steps": [{"kind": "click", "message": "Far", "x": 30, "y": 4}]}', "control", 10, 10
        )
    with pytest.raises(Problem):
        actions("not json", "control", 10, 10)
    with pytest.raises(Problem):
        actions(
            '{"steps": [{"kind": "hotkey", "message": "Run", "keys": "win+r"}]}', "control", 9, 9
        )


def test_live_client_streams_and_reports(app):
    server = Server(
        [call("c1", [{"kind": "type", "message": "Write", "text": "Reef"}]), answer("All set.")]
    )
    live = Live(f"ws://127.0.0.1:{server.port}/v1/realtime?model=m", "secret")
    acted, said, finished, audio = [], [], [], []
    live.acted.connect(lambda cid, args: acted.append((cid, json.loads(args))))
    live.spoke.connect(said.append)
    live.finished.connect(finished.append)
    live.audio.connect(audio.append)
    try:
        live.start()
        live.configure("control", 800, 600)
        live.say("Write Reef")
        live.frame(b"jpeg")
        live.respond()
        assert until(app, lambda: acted)
        assert acted == [("c1", {"steps": [{"kind": "type", "message": "Write", "text": "Reef"}]})]
        live.result("c1", "done")
        live.listen(b"\x00\x01")
        live.respond()
        assert until(app, lambda: said)
        assert said == ["All set."] and finished == [True, False]
        assert audio == [b"\x00\x00\x00"]
        assert server.headers["Authorization"] == "Bearer secret"
        assert server.kinds()[:4] == ["session.update", "message", "message", "response.create"]
        session = server.received[0]["session"]
        assert session["tools"][0]["name"] == "computer"
        assert "800 by 600" in session["instructions"]
        image = server.received[2]["item"]["content"][0]
        assert image == {"type": "input_image", "image_url": "data:image/jpeg;base64,anBlZw=="}
        assert server.received[4]["item"] == {
            "type": "function_call_output",
            "call_id": "c1",
            "output": "done",
        }
        assert server.received[5] == {"type": "input_audio_buffer.append", "audio": "AAE="}
    finally:
        live.close()
        server.close()


def frame():
    image = QImage(800, 600, QImage.Format_RGB32)
    image.fill(0xFFFFFF)
    return Frame(image, 800, 600, 1)


def test_live_session_drives_review_and_desktop_checks(window, monkeypatch, app):
    from scubadive.provider import Provider

    server = Server(
        [
            call("c1", [{"kind": "click", "message": "Open the menu", "x": 20, "y": 10}]),
            answer("The menu is open."),
        ]
    )
    guard = Mock()
    monkeypatch.setattr("scubadive.desktop.capture", lambda *a, **k: frame())
    monkeypatch.setattr("scubadive.desktop.Guard", lambda stop: guard)
    window.provider = Provider(f"http://127.0.0.1:{server.port}/v1", "m", realtime="m")
    try:
        window.select("control")
        window.edit.setText("Open the menu")
        window.submit()
        assert until(app, lambda: window.pending, 15)
        frame_sent, (step,) = window.pending
        assert step.kind == "click" and window.live_call == "c1"
        assert window.review.approve.isVisible()  # Review each step still applies.
        window.approve()
        assert until(app, lambda: window.notice.text() == "The menu is open.", 15)
        guard.send.assert_called_once()
        kinds = server.kinds()
        assert kinds.count("response.create") == 2
        assert "function_call_output" in kinds and kinds.count("message") >= 3
        request = json.loads(server.received[1]["item"]["content"][0]["text"])
        assert request == {"task": "Open the menu", "mode": "control"}
        assert window.session == [{"task": "Open the menu", "result": "The menu is open."}]
        assert window.live is not None  # The session stays open for follow-ups.
        window.stop.click()  # End dive
        assert window.live is None
    finally:
        window.end_session()
        server.close()


def test_live_step_is_answered_when_paused(window, monkeypatch, app):
    from scubadive.provider import Provider

    window.provider = Provider("http://127.0.0.1:9/v1", "m", realtime="m")
    window.select("control")
    window.live = live = Mock()
    window.task = "Open"
    window.paused = True
    window.live_frame = frame()
    window.live_acted(
        "c9", json.dumps({"steps": [{"kind": "click", "message": "Go", "x": 1, "y": 1}]})
    )
    live.result.assert_called_once()
    assert "control" in live.result.call_args.args[1]
    assert window.pending is None
    window.live = None


def test_live_rejects_invalid_steps_and_asks_again(window, app):
    from scubadive.provider import Provider

    window.provider = Provider("http://127.0.0.1:9/v1", "m", realtime="m")
    window.select("control")
    window.live = live = Mock()
    window.task = "Open"
    window.live_frame = frame()
    window.live_acted("c2", json.dumps({"steps": [{"kind": "exec", "message": "Run"}]}))
    assert live.result.call_args.args[0] == "c2"
    assert live.result.call_args.args[1].startswith("Rejected")
    live.respond.assert_called_once()
    assert window.pending is None
    window.live = None
