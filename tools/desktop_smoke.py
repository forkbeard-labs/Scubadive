"""Live input test for an isolated worker. The target is a disposable Qt window."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QRect, QSettings, Qt, QTemporaryDir, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton, QVBoxLayout, QWidget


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
    # A Windows venv can start Python through a redirector with a different PID.
    print(int(window.winId()), os.getpid(), flush=True)
    QTimer.singleShot(25000, app.quit)
    return app.exec()


def exercise(panel, task, expected, *, level="review"):
    # A fresh foreground target for each task keeps activation independent of prior input.
    panel.select("control")
    panel.run.setCurrentIndex(panel.run.findData(level))
    automatic = level != "review"
    panel.edit.setText(task)
    panel.go.click()
    child = QProcess()
    child.start(sys.executable, [str(Path(__file__).resolve()), "--target"])
    try:
        for _ in range(300):
            QTest.qWait(50)
            if panel.pending or panel.isVisible():
                break
        if not panel.pending:
            raise RuntimeError(f"No proposal for {expected}. {panel.notice.text()}")
        frame, (action, *_) = panel.pending
        hwnd, pid = map(int, bytes(child.readLine()).split())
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
            QTest.qWait(50)
            if panel.isVisible():
                break
        if bytes(child.readAllStandardOutput()).strip() != expected.encode():
            raise RuntimeError(f"Target did not receive {expected}. {panel.notice.text()}")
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
    QTest.qWait(250)
    excluded_from_capture(panel)
    exercise(panel, "Type Reef", "typed")
    exercise(panel, "Click Snorkeling", "clicked")
    exercise(panel, "Click Snorkeling", "clicked", level="clicks")
    exercise(panel, "Press Ctrl+A", "selected")
    exercise(panel, "Type Reef", "typed", level="all")
    panel.close()


def excluded_from_capture(panel):
    """With display affinity set, the review panel must not change a screenshot."""
    from scubadive import desktop

    if not panel.excluded:
        notice = "::warning::" if os.getenv("GITHUB_ACTIONS") else ""
        print(f"{notice}Windows did not exclude Scubadive from screen capture", flush=True)
        return
    panel.hide()
    panel.review.present("CAPTURE CHECK", "This panel should not appear in screenshots.")
    QTest.qWait(400)
    shown = desktop.capture(False)
    rect = panel.review.frameGeometry()
    panel.review.hide()
    QTest.qWait(400)
    hidden = desktop.capture(False)
    scale = shown.image.width() / shown.width * panel.review.devicePixelRatioF()
    area = QRect(*(round(v * scale) for v in (rect.x(), rect.y(), rect.width(), rect.height())))
    if desktop.changed(shown.image.copy(area), hidden.image.copy(area), 0.02):
        raise RuntimeError("The review panel appeared in a screenshot")
    panel.show()
    print("Verified that Scubadive's panels stay out of screenshots", flush=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        if os.getenv("GITHUB_ACTIONS"):
            print(f"::error::{type(e).__name__} - {e}", flush=True)
        raise
