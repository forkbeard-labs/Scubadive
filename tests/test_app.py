from unittest.mock import Mock

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage

from scubadive.actions import MAX_STEPS, Action, Problem
from scubadive.app import Assistant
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


@pytest.fixture
def timers(monkeypatch):
    # Drive delayed steps deterministically, including the generation check in later().
    queue = []
    timer = Mock()
    timer.singleShot.side_effect = lambda ms, fn: queue.append(fn)
    monkeypatch.setattr("scubadive.app.QTimer", timer)
    return queue


def test_auto_click_is_opt_in_and_remembered(window):
    assert window.auto_click.isHidden()
    window.select("control")
    assert not window.auto_click.isChecked()
    assert window.go.text() == "Review action"
    window.auto_click.click()
    assert window.go.text() == "Start task"
    window.select("guide")
    assert window.auto_click.isHidden()
    settings = QSettings(window.settings.fileName(), QSettings.IniFormat)
    reopened = Assistant(Provider("", "model"), settings)
    try:
        reopened.select("control")
        assert reopened.auto_click.isChecked()
        assert reopened.go.text() == "Start task"
        reopened.auto_click.click()
        assert reopened.go.text() == "Review action"
        assert not window.settings.value("control/autoClick", type=bool)
    finally:
        reopened.close()


def test_click_still_waits_by_default(window, timers):
    window.select("control")
    guard = window.guard = Mock()
    window.propose(frame(), Action("click", "Open", 20, 10))
    assert window.review.approve.isVisible()
    assert not timers
    guard.send.assert_not_called()


@pytest.mark.parametrize("kind", ["type", "press", "scroll"])
def test_auto_click_only_applies_to_clicks(window, timers, kind):
    window.select("control")
    window.auto_click.click()
    guard = window.guard = Mock()
    step = {
        "type": Action("type", "Write", text="Reef"),
        "press": Action("press", "Next", key="tab"),
        "scroll": Action("scroll", "Read", 20, 10, direction="down"),
    }[kind]
    window.propose(frame(), step)
    assert window.review.approve.isVisible()
    assert not timers
    guard.send.assert_not_called()


@pytest.mark.parametrize("before_dispatch", [False, True])
def test_cancel_prevents_scheduled_click(window, timers, before_dispatch):
    window.select("control")
    window.auto_click.click()
    guard = window.guard = Mock()
    window.propose(frame(), Action("click", "Open", 20, 10))
    assert window.marker.isVisible()
    assert not window.review.approve.isVisible()
    if before_dispatch:
        timers.pop(0)()  # Marker hidden, waiting for a fresh focus and screen check.
    window.cancel()
    window.propose(frame(), Action("press", "Next", key="tab"))
    timers.pop(0)()
    assert not timers
    assert window.review.approve.isVisible()
    guard.send.assert_not_called()


def test_model_auto_clicks_until_a_non_click_step(window, timers):
    window.provider = Provider("", "model")
    window.select("control")
    window.auto_click.click()
    guard = window.guard = Mock()
    f = frame()
    steps = [
        Action("click", "File", 20, 10),
        Action("click", "Save as", 24, 45),
        Action("type", "Write", text="Reef"),
    ]
    window.observe = lambda: window.propose(f, steps[len(window.history)])
    window.observe()
    while timers:
        timers.pop(0)()
    assert [c.args for c in guard.send.call_args_list] == [(f, steps[0]), (f, steps[1])]
    assert window.pending == (f, steps[2])
    assert window.review.approve.isVisible()


def test_model_auto_clicks_obey_step_limit(window, timers):
    window.provider = Provider("", "model")
    window.select("control")
    window.auto_click.click()
    guard = window.guard = Mock()
    window.history = [{}] * (MAX_STEPS - 1)
    window.observe = Mock()
    window.propose(frame(), Action("click", "Open", 20, 10))
    while timers:
        timers.pop(0)()
    guard.send.assert_called_once()
    window.observe.assert_not_called()
    assert "limit" in window.notice.text()


def test_auto_click_stops_on_guard_error(window, timers):
    window.select("control")
    window.auto_click.click()
    guard = window.guard = Mock()
    guard.send.side_effect = Problem("The target changed.")
    window.propose(frame(), Action("click", "Open", 20, 10))
    while timers:
        timers.pop(0)()
    guard.send.assert_called_once()
    assert window.pending is None
    assert "target changed" in window.notice.text()


def test_guide_never_sends(window):
    window.select("control")
    window.auto_click.click()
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


def test_settle_waits_for_a_stable_screen(window, timers, monkeypatch):
    samples = iter([b"\x00" * 30, b"\xff" * 30, b"\x10" * 30, b"\x10" * 30, b"\x10" * 30])
    taken = []

    def sample():
        taken.append(1)
        return next(samples)

    monkeypatch.setattr("scubadive.desktop.sample", sample)
    done = Mock()
    window.settle(done)
    while timers and not done.called:
        timers.pop(0)()
    done.assert_called_once()
    assert len(taken) == 4


def test_settle_gives_up_on_animation(window, timers, monkeypatch):
    values = iter(range(1000))
    monkeypatch.setattr("scubadive.desktop.sample", lambda: bytes([next(values) * 50 % 250]) * 30)
    done = Mock()
    window.settle(done, polls=5)
    count = 0
    while timers:
        timers.pop(0)()
        count += 1
    done.assert_called_once()
    assert count == 6
