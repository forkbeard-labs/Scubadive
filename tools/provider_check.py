"""Check a configured model endpoint without touching the desktop.

Draws a synthetic window with a Save button, asks the vision planner and, when
SCUBADIVE_REALTIME_MODEL is set, a live session to click it, and checks that the
click lands on the button. No input is sent to the computer.

    uv run --locked python tools/provider_check.py

Uses the same environment variables as Scubadive: SCUBADIVE_BASE_URL, OPENAI_API_KEY
or SCUBADIVE_API_KEY, SCUBADIVE_MODEL and SCUBADIVE_REALTIME_MODEL.
"""

import json
import sys
import time

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

TASK = "Click the Save button."
BUTTON = QRect(1020, 600, 220, 72)


def screen():
    """A plain dialog with one obvious Save button, 1440 x 810 like a scaled screen."""
    image = QImage(1440, 810, QImage.Format_RGB32)
    image.fill(QColor("#dfe6ec"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.fillRect(QRect(200, 120, 1100, 600), QColor("white"))
    p.setPen(QColor("#1b2a36"))
    font = QFont("DejaVu Sans")
    font.setPixelSize(34)
    font.setBold(True)
    p.setFont(font)
    p.drawText(QRect(260, 160, 900, 60), Qt.AlignLeft, "Dive log: unsaved changes")
    font.setBold(False)
    font.setPixelSize(26)
    p.setFont(font)
    p.drawText(QRect(260, 250, 980, 120), Qt.TextWordWrap, "Save the note before closing.")
    p.setBrush(QColor("#1f6feb"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(BUTTON, 12, 12)
    p.setPen(QColor("white"))
    font.setBold(True)
    p.setFont(font)
    p.drawText(BUTTON, Qt.AlignCenter, "Save")
    p.end()
    return image


def jpeg(image):
    from scubadive.desktop import Frame

    return Frame(image, image.width(), image.height(), None).jpeg()


def on_button(action):
    return action.kind == "click" and BUTTON.adjusted(-8, -8, 8, 8).contains(action.x, action.y)


def check_vision(provider, image):
    steps = provider.plan(TASK, "control", jpeg(image), image.width(), image.height(), [])
    first = steps[0]
    ok = on_button(first)
    print(f"Vision planner: {first.label} ({'on the button' if ok else 'missed'})", flush=True)
    return ok


def check_live(provider, image, app, seconds=90):
    from scubadive.realtime import Live, actions, url

    live = Live(url(provider.url, provider.realtime), provider.key)
    calls, words, done, problems, audio = [], [], [], [], []
    live.acted.connect(lambda call_id, arguments: calls.append((call_id, arguments)))
    live.spoke.connect(words.append)
    live.finished.connect(done.append)
    live.warned.connect(problems.append)
    live.failed.connect(problems.append)
    live.audio.connect(lambda pcm: audio.append(len(pcm)))

    def wait(condition):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not problems:
            app.processEvents()
            if condition():
                return True
            time.sleep(0.02)
        return False

    try:
        live.start()
        live.configure("control", image.width(), image.height())
        live.say(json.dumps({"task": TASK, "mode": "control"}))
        live.frame(jpeg(image))
        live.respond()
        if not wait(lambda: calls):
            print(f"Live session: no action. {' '.join(problems)}", flush=True)
            return False
        call_id, arguments = calls[0]
        steps = actions(arguments, "control", image.width(), image.height())
        aimed = on_button(steps[0])
        print(f"Live session: {steps[0].label} ({'on the button' if aimed else 'missed'})")
        live.result(call_id, json.dumps({"result": "done"}))
        live.frame(jpeg(image))
        live.respond()
        answered = wait(lambda: len(done) >= 2)
        print(f"Live session said: {' '.join(words) or '(nothing)'}", flush=True)
        print(f"Live session audio: {sum(audio)} bytes of speech", flush=True)
        return aimed and answered and not problems
    finally:
        live.close()


def main():
    from scubadive.actions import Problem
    from scubadive.provider import Provider

    app = QApplication.instance() or QApplication([])
    try:
        provider = Provider.from_env()
    except Problem as e:
        print(e)
        return 2
    if not provider.model:
        print("Set SCUBADIVE_MODEL or SCUBADIVE_REALTIME_MODEL first.")
        return 2
    image = screen()
    results = []
    try:
        if provider.model and provider.model != provider.realtime:
            results.append(check_vision(provider, image))
        if provider.realtime:
            results.append(check_live(provider, image, app))
    except Problem as e:
        print(f"Failed: {e}")
        return 1
    print("PASS" if all(results) else "FAIL", flush=True)
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
