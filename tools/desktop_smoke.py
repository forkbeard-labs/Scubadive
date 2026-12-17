"""Live input test for an isolated worker. The target is a disposable Qt window."""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

from PySide6.QtCore import QProcess, QRect, QSettings, Qt, QTemporaryDir, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QVBoxLayout, QWidget


def wait(ms):
    """Process events without holding the GIL, so planning threads keep running."""
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)


def until(condition, ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        wait(50)
        if condition():
            return True
    return False


def target(app):
    window = QWidget()
    window.setWindowTitle("Scubadive test fixture")
    window.setStyleSheet("font-size: 28px; background: white; color: black;")
    layout = QVBoxLayout(window)
    field = QLineEdit("Coral")
    field.deselect()
    button = QPushButton("Snorkeling")
    layout.addWidget(field)
    layout.addWidget(button)

    def received(event):
        print(event, flush=True)
        QTimer.singleShot(500, app.quit)

    button.clicked.connect(lambda: received("clicked"))
    field.textChanged.connect(lambda text: received("typed") if text == "CoralReef" else None)
    field.selectionChanged.connect(
        lambda: received("selected") if field.selectedText() == "Coral" else None
    )
    window.setGeometry(70, 150, 360, 190)
    window.show()
    window.activateWindow()
    field.setFocus()
    field.end(False)
    app.processEvents()
    ratio = window.devicePixelRatioF()

    def physical(widget):
        point = widget.mapToGlobal(widget.rect().center())
        return f"{round(point.x() * ratio)} {round(point.y() * ratio)}"

    # A Windows venv can start Python through a redirector with a different PID. The
    # centers in physical pixels let a scripted model aim without reading the screen.
    print(int(window.winId()), os.getpid(), physical(field), physical(button), flush=True)
    QTimer.singleShot(25000, app.quit)
    return app.exec()


def exercise(panel, task, expected, *, level="review"):
    # A fresh foreground target for each task keeps activation independent of prior input.
    from scubadive import desktop

    panel.select("control")
    panel.run.setCurrentIndex(panel.run.findData(level))
    automatic = level != "review"
    before = desktop.pointer()
    panel.edit.setText(task)
    panel.go.click()
    child = QProcess()
    child.start(sys.executable, [str(Path(__file__).resolve()), "--target"])
    try:
        for _ in range(300):
            wait(50)
            if panel.pending or panel.isVisible():
                break
        if not panel.pending:
            raise RuntimeError(f"No proposal for {expected}. {panel.notice.text()}")
        frame, (action, *_) = panel.pending
        hwnd, pid = map(int, bytes(child.readLine()).split()[:2])
        target_focus = (hwnd, pid) if sys.platform == "win32" else hwnd
        if frame.focus != target_focus:
            raise RuntimeError(f"Expected focus {target_focus} for {expected}, got {frame.focus}")
        if expected == "clicked":
            x, y = frame.target(action)
            scale = QApplication.primaryScreen().devicePixelRatio()
            if not (70 <= x / scale <= 430 and 245 <= y / scale <= 340):
                raise RuntimeError("The target is outside the test button")
            if sys.platform == "win32":
                accessible(frame)
        if child.canReadLine():
            raise RuntimeError("Input arrived before the target preview")
        if automatic:
            if panel.review.approve.isVisible():
                raise RuntimeError("Automatic click prompted for approval")
        else:
            QTest.mouseClick(panel.review.approve, Qt.LeftButton)
        for _ in range(80):
            wait(50)
            if panel.isVisible():
                break
        if bytes(child.readAllStandardOutput()).strip() != expected.encode():
            raise RuntimeError(f"Target did not receive {expected}. {panel.notice.text()}")
        after = desktop.pointer()
        if expected == "clicked" and max(abs(a - b) for a, b in zip(before, after)) > 3:
            raise RuntimeError(f"The pointer was not returned: {before} became {after}")
        print(f"Verified {expected} in the test window ({level})", flush=True)
    finally:
        panel.cancel()
        if not child.waitForFinished(1200):
            child.kill()
            child.waitForFinished(3000)


def accessible(frame):
    """Windows UI Automation should report the fixture's button by name."""
    import time

    from scubadive import desktop

    start = time.monotonic()
    found = desktop.elements(frame)
    took = time.monotonic() - start
    if not any(e["name"] == "Snorkeling" and e["role"] == "button" for e in found):
        from scubadive.access import LAST_ERROR

        raise RuntimeError(f"UI Automation did not report the button: {LAST_ERROR} {found[:10]}")
    print(f"Verified UI Automation: {len(found)} controls in {took:.2f} s", flush=True)


def main():
    if sys.argv[1:] == ["--target"]:
        return target(QApplication([]))
    if os.getenv("RUNNER_ENVIRONMENT") != "github-hosted" and sys.argv[1:] != [
        "--isolated-display"
    ]:
        raise SystemExit("Only run this test on a disposable, isolated display.")
    from scubadive.app import Assistant
    from scubadive.provider import Provider

    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    temp = QTemporaryDir()
    if not temp.isValid():
        raise RuntimeError("Cannot isolate desktop test settings")
    panel = Assistant(Provider(""), QSettings(temp.filePath("test.ini"), QSettings.IniFormat))
    panel.show()
    wait(250)
    excluded_from_capture(panel)
    exercise(panel, "Type Reef", "typed")
    exercise(panel, "Click Snorkeling", "clicked")
    exercise(panel, "Click Snorkeling", "clicked", level="clicks")
    exercise(panel, "Press Ctrl+A", "selected")
    exercise(panel, "Type Reef", "typed", level="all")
    takeover(panel)
    panel.close()
    model_session(temp)
    live_session(temp)


def fixture():
    child = QProcess()
    child.start(sys.executable, [str(Path(__file__).resolve()), "--target"])
    if not until(child.canReadLine, 15000):
        raise RuntimeError("The test window did not start")
    _, _, *centers = map(int, bytes(child.readLine()).split())
    return child, centers


def stop(child):
    if not child.waitForFinished(1200):
        child.kill()
        child.waitForFinished(3000)


def output(child):
    return bytes(child.readAllStandardOutput()).strip()


def tap(*keys):
    """Press keys from another process, as a person would during a task."""
    script = (
        "import time\nfrom pynput.keyboard import Controller, Key\nc = Controller()\n"
        f"for k in {list(keys)!r}:\n    c.tap(getattr(Key, k))\n    time.sleep(0.2)\n"
    )
    helper = QProcess()
    helper.start(sys.executable, ["-c", script])
    if not helper.waitForFinished(15000) or helper.exitCode():
        raise RuntimeError("Could not send keys from a helper process")


def takeover(panel):
    """A key from outside pauses before input, Resume looks again, Esc twice ends."""
    panel.select("control")
    panel.run.setCurrentIndex(panel.run.findData("review"))
    panel.edit.setText("Click Snorkeling")
    panel.go.click()
    child, _ = fixture()
    try:
        if not until(lambda: panel.pending, 20000):
            raise RuntimeError(f"No proposal before takeover. {panel.notice.text()}")
        tap("shift")
        if not until(lambda: panel.paused, 5000):
            raise RuntimeError("A key from another process did not pause the task")
        wait(500)
        if output(child):
            raise RuntimeError("Input arrived while paused")
        QTest.mouseClick(panel.review.approve, Qt.LeftButton)  # Resume
        if not until(lambda: panel.pending, 20000):
            raise RuntimeError(f"Resume did not look again. {panel.notice.text()}")
        QTest.mouseClick(panel.review.approve, Qt.LeftButton)
        if not until(lambda: output(child) == b"clicked", 5000):
            raise RuntimeError("The step after Resume did not arrive")
        print("Verified that a takeover pauses and Resume continues", flush=True)
    finally:
        panel.cancel()
        stop(child)
    panel.edit.setText("Click Snorkeling")
    panel.go.click()
    child, _ = fixture()
    try:
        if not until(lambda: panel.pending, 20000):
            raise RuntimeError(f"No proposal before Esc. {panel.notice.text()}")
        tap("esc", "esc")
        if not until(lambda: "Dive ended" in panel.notice.text(), 5000):
            raise RuntimeError("Esc twice did not end the dive")
        wait(500)
        if output(child):
            raise RuntimeError("Input arrived after Esc")
        print("Verified that Esc twice ends the dive", flush=True)
    finally:
        panel.cancel()
        stop(child)


class Model(BaseHTTPRequestHandler):
    """A scripted OpenAI-compatible vision endpoint. Each request takes the next reply."""

    replies = []
    requests = []
    scale = 1.0

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        content = body["messages"][1]["content"]
        Model.requests.append(json.loads(content[0]["text"]))
        reply = Model.replies.pop(0) if Model.replies else {"kind": "done", "message": "Done."}
        self.send_response(200)
        self.end_headers()
        message = {"content": json.dumps(reply)}
        self.wfile.write(json.dumps({"choices": [{"message": message}]}).encode())


def aim(point):
    """Physical pixels to image pixels, as a model would see them."""
    return {"x": int(point[0] * Model.scale), "y": int(point[1] * Model.scale)}


def model_session(temp):
    """A scripted model drives a sequence, then a follow-up with a correction."""
    from scubadive.app import Assistant
    from scubadive.desktop import MODEL_SIZE
    from scubadive.provider import Provider

    screen = QApplication.primaryScreen()
    physical = screen.geometry().size() * screen.devicePixelRatio()
    Model.scale = min(1.0, MODEL_SIZE / max(physical.width(), physical.height()))
    server = HTTPServer(("127.0.0.1", 0), Model)
    Thread(target=server.serve_forever, daemon=True).start()
    provider = Provider(f"http://127.0.0.1:{server.server_port}/v1", "scripted")
    panel = Assistant(provider, QSettings(temp.filePath("model.ini"), QSettings.IniFormat))
    panel.show()
    try:
        panel.select("control")
        panel.run.setCurrentIndex(panel.run.findData("all"))
        child, (fx, fy, bx, by) = fixture()
        Model.replies[:] = [
            {
                "steps": [
                    {"kind": "click", **aim((fx, fy)), "message": "Focus the field"},
                    {"kind": "press", "key": "end", "message": "Go to the end"},
                    {"kind": "type", "text": "Reef", "message": "Add Reef"},
                ]
            },
            {"kind": "done", "message": "Added Reef."},
        ]
        wait(800)
        panel.edit.setText("Add Reef to the field")
        panel.go.click()
        if not until(lambda: panel.notice.text() == "Added Reef.", 30000):
            raise RuntimeError(f"The scripted sequence did not finish. {panel.notice.text()}")
        if output(child) != b"typed" or not panel.session:
            raise RuntimeError("The sequence did not type into the field or was not remembered")
        stop(child)
        print("Verified a three-step model sequence in Run automatically", flush=True)

        panel.run.setCurrentIndex(panel.run.findData("review"))
        child, (fx, fy, bx, by) = fixture()
        press = {"kind": "click", **aim((bx, by)), "message": "Press the button"}
        Model.replies[:] = [press, press, {"kind": "done", "message": "Pressed."}]
        wait(800)
        panel.edit.setText("Now press the button")
        panel.go.click()
        if not until(lambda: panel.pending, 30000):
            raise RuntimeError(f"No follow-up proposal. {panel.notice.text()}")
        if Model.requests[-1].get("earlier", [{}])[0].get("task") != "Add Reef to the field":
            raise RuntimeError("The follow-up did not include the earlier task")
        tap("shift")
        if not until(lambda: panel.paused, 5000):
            raise RuntimeError("The model task did not pause")
        panel.summon()
        panel.edit.setText("Use the Snorkeling button")
        panel.submit()
        if not until(lambda: panel.pending, 30000):
            raise RuntimeError("No proposal after the correction")
        if Model.requests[-1].get("corrections") != ["Use the Snorkeling button"]:
            raise RuntimeError("The correction did not reach the model")
        QTest.mouseClick(panel.review.approve, Qt.LeftButton)
        if not until(lambda: output(child) == b"clicked", 5000):
            raise RuntimeError("The corrected step did not arrive")
        stop(child)
        print("Verified follow-up context, pause and a correction with a model", flush=True)
    finally:
        panel.close()
        server.shutdown()


def excluded_from_capture(panel):
    """With display affinity set, the review panel must not change a screenshot."""
    from scubadive import desktop

    if not panel.excluded:
        notice = "::warning::" if os.getenv("GITHUB_ACTIONS") else ""
        print(f"{notice}Windows did not exclude Scubadive from screen capture", flush=True)
        return
    panel.hide()
    panel.review.present("CAPTURE CHECK", "This panel should not appear in screenshots.")
    wait(400)
    shown = desktop.capture(False)
    rect = panel.review.frameGeometry()
    panel.review.hide()
    wait(400)
    hidden = desktop.capture(False)
    scale = shown.image.width() / shown.width * panel.review.devicePixelRatioF()
    area = QRect(*(round(v * scale) for v in (rect.x(), rect.y(), rect.width(), rect.height())))
    if desktop.changed(shown.image.copy(area), hidden.image.copy(area), 0.02):
        raise RuntimeError("The review panel appeared in a screenshot")
    panel.show()
    print("Verified that Scubadive's panels stay out of screenshots", flush=True)


def live_session(temp):
    """A scripted realtime WebSocket server drives a live session with real input."""
    from websockets.sync.server import serve

    from scubadive.app import Assistant
    from scubadive.provider import Provider

    child, (fx, fy, bx, by) = fixture()
    replies = [
        [
            {
                "type": "response.function_call_arguments.done",
                "call_id": "live-1",
                "name": "computer",
                "arguments": json.dumps(
                    {
                        "steps": [
                            {"kind": "click", **aim((fx, fy)), "message": "Focus the field"},
                            {"kind": "press", "key": "end", "message": "Go to the end"},
                            {"kind": "type", "text": "Reef", "message": "Add Reef"},
                        ]
                    }
                ),
            },
            {"type": "response.done", "response": {"output": []}},
        ],
        [
            {"type": "response.output_audio_transcript.done", "transcript": "Added Reef live."},
            {"type": "response.done", "response": {"output": []}},
        ],
    ]
    received = []

    def handle(socket):
        for message in socket:
            event = json.loads(message)
            received.append(event["type"])
            if event["type"] == "response.create" and replies:
                for reply in replies.pop(0):
                    socket.send(json.dumps(reply))

    server = serve(handle, "127.0.0.1", 0, max_size=None)
    Thread(target=server.serve_forever, daemon=True).start()
    port = server.socket.getsockname()[1]
    provider = Provider(f"http://127.0.0.1:{port}/v1", "live", realtime="live")
    panel = Assistant(provider, QSettings(temp.filePath("live.ini"), QSettings.IniFormat))
    panel.show()
    try:
        panel.select("control")
        panel.run.setCurrentIndex(panel.run.findData("all"))
        wait(800)
        panel.edit.setText("Add Reef to the field")
        panel.go.click()
        if not until(lambda: panel.notice.text() == "Added Reef live.", 30000):
            raise RuntimeError(f"The live session did not finish. {panel.notice.text()}")
        if output(child) != b"typed":
            raise RuntimeError("The live session did not type into the field")
        if received.count("response.create") != 2 or "session.update" not in received:
            raise RuntimeError(f"Unexpected live events: {received}")
        print("Verified a live realtime session acting on the desktop", flush=True)
    finally:
        panel.close()
        stop(child)
        server.shutdown()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        if os.getenv("GITHUB_ACTIONS"):
            print(f"::error::{type(e).__name__} - {e}", flush=True)
        raise
