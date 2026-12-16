from unittest.mock import Mock

from PySide6.QtGui import QImage

from scubadive.actions import MAX_STEPS, Action
from scubadive.desktop import Frame
from scubadive.provider import Provider


def frame():
    image = QImage(800, 600, QImage.Format_RGB32)
    image.fill(0xFFFFFF)
    return Frame(image, 800, 600, 1)


def test_practice(window):
    window.go.click()
    assert window.note.text() == "Your dive note"
    window.go.click()
    assert window.note.text() == "Two manta rays at 18 m"
    window.go.click()
    assert "saved" in window.notice.text()
    window.edit.setText("Clear note")
    window.go.click()
    window.stop.click()
    assert window.pending is None
    assert "manta" in window.note.text()


def test_transcript_is_not_submitted(window):
    window.select("control")
    window.transcript("Click File")
    assert window.edit.text() == "Click File"
    assert not window.review.isVisible()
    assert window.pending is None


def test_cancel_discards_late_results(window):
    window.select("control")
    window.edit.setText("Press Tab")
    window.submit()
    token = window.generation
    window.cancel()
    called = Mock()
    window.receive(token, called, Action("press", "Send", key="enter"))
    called.assert_not_called()
    assert not window.review.isVisible()


def test_one_approval_one_input(window):
    window.select("control")
    guard = window.guard = Mock()
    f = frame()
    step = Action("type", "Fill field", text="reef")
    window.propose(f, step)
    guard.send.assert_not_called()
    pending = []
    window.later = lambda ms, fn: pending.append(fn)
    window.review.approve.click()
    window.approve()
    assert len(pending) == 1
    pending.pop()()
    guard.send.assert_called_once_with(f, step)


def test_guide_never_sends(window):
    window.select("guide")
    window.guard = Mock()
    window.propose(frame(), Action("point", "Look here", 30, 30))
    assert window.marker.isVisible()
    window.later = lambda ms, fn: None
    window.dispatch(*window.pending)
    window.guard.send.assert_not_called()


def test_limit(window):
    window.select("guide")
    window.provider = Provider("", "model")
    window.history = [{}] * (MAX_STEPS - 1)
    window.later = lambda ms, fn: fn()
    window.dispatch(frame(), Action("point", "Here", 10, 10))
    assert "limit" in window.notice.text()


def test_long_text_is_visible_at_review(window):
    window.select("control")
    step = Action("type", "Write to the current field", text="W" * 160)
    window.propose(frame(), step)
    label = window.review.action
    assert label.text().replace("\n", "") == step.label
    assert label.sizeHint().width() <= label.width()
    assert label.sizeHint().height() <= label.height()


def test_takeover_excludes_the_resized_review_panel(window, app):
    window.select("control")
    guard = window.guard = Mock()
    window.review.present("CONTROL", "Reading the screen…")
    app.processEvents()
    window.propose(frame(), Action("click", "Choose this", 50, 50))
    app.processEvents()
    panel = window.review
    panel.resize(panel.width(), panel.height() + 25)
    app.processEvents()
    pos = panel.approve.mapToGlobal(panel.approve.rect().center())
    ratio = panel.devicePixelRatioF()
    assert guard.panel.contains(round(pos.x() * ratio), round(pos.y() * ratio))
