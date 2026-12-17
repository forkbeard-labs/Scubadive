import sys
import types
from unittest.mock import Mock, call

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage

from scubadive.actions import MAX_STEPS, Action, Problem, Stale
from scubadive.app import Assistant
from scubadive.desktop import Frame
from scubadive.provider import Provider


def frame():
    image = QImage(800, 600, QImage.Format_RGB32)
    image.fill(0xFFFFFF)
    return Frame(image, 800, 600, 1)


@pytest.fixture
def timers(monkeypatch):
    # Drive delayed steps deterministically, including the generation check in later().
    queue = []
    timer = Mock()
    timer.singleShot.side_effect = lambda ms, fn: queue.append(fn)
    monkeypatch.setattr("scubadive.app.QTimer", timer)
    return queue


def drain(timers, limit=200):
    while timers and limit:
        timers.pop(0)()
        limit -= 1


def level(window, key):
    window.run.setCurrentIndex(window.run.findData(key))


def running(window, task="Save the note", model=True):
    """Put the window in the middle of a Control task, as after submit and countdown."""
    if model:
        window.provider = Provider("", "model")
    window.select("control")
    window.task = task
    window.hide()
    guard = window.guard = Mock()
    return guard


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
    assert window.task is None


def test_voice_can_run_at_once_when_chosen(window, timers):
    window.select("control")
    window.run_voice.setChecked(True)
    window.transcript("Click File")
    assert window.task == "Click File"
    assert window.spoken
    assert window.isHidden()


def test_cancel_discards_late_results(window):
    window.select("control")
    window.edit.setText("Press Tab")
    window.submit()
    token = window.generation
    window.cancel()
    called = Mock()
    window.receive(token, called, (Action("press", "Send", key="enter"),))
    called.assert_not_called()
    assert not window.review.isVisible()


def test_one_approval_one_input(window):
    guard = running(window, model=False)
    f = frame()
    step = Action("type", "Fill field", text="reef")
    window.propose(f, (step,))
    guard.send.assert_not_called()
    pending = []
    window.later = lambda ms, fn: pending.append(fn)
    window.review.approve.click()
    window.approve()
    assert len(pending) == 1
    pending.pop()()
    guard.send.assert_called_once_with(f, step, first=True)


def test_run_levels_are_opt_in_and_remembered(window, tmp_path):
    assert window.run.isHidden()
    window.select("control")
    assert window.level() == "review"
    assert window.go.text() == "Review action"
    level(window, "clicks")
    assert window.go.text() == "Start task"
    level(window, "all")
    assert window.go.text() == "Run task"
    window.select("guide")
    assert window.run.isHidden()
    settings = QSettings(window.settings.fileName(), QSettings.IniFormat)
    reopened = Assistant(Provider("", "model"), settings)
    try:
        reopened.select("control")
        assert reopened.level() == "all"
        assert reopened.go.text() == "Run task"
    finally:
        reopened.close()


def test_version_two_auto_click_setting_migrates(app, tmp_path):
    settings = QSettings(str(tmp_path / "old.ini"), QSettings.IniFormat)
    settings.setValue("control/autoClick", True)
    window = Assistant(Provider(""), settings)
    try:
        assert window.level() == "clicks"
        level(window, "review")
        assert not settings.contains("control/autoClick")
        assert settings.value("control/autonomy") == "review"
    finally:
        window.close()


def test_click_still_waits_by_default(window, timers):
    guard = running(window, model=False)
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    assert window.review.approve.isVisible()
    drain(timers)
    guard.send.assert_not_called()


@pytest.mark.parametrize(
    "step",
    [
        Action("type", "Write", text="Reef"),
        Action("press", "Next", key="tab"),
        Action("scroll", "Read", 20, 10, direction="down"),
        Action("hotkey", "Save", keys="ctrl+s"),
    ],
)
def test_auto_clicks_only_apply_to_clicks(window, timers, step):
    guard = running(window, model=False)
    level(window, "clicks")
    window.propose(frame(), (step,))
    assert window.review.approve.isVisible()
    drain(timers)
    guard.send.assert_not_called()


@pytest.mark.parametrize("kind", ["click", "double_click", "right_click"])
def test_auto_clicks_include_other_buttons(window, timers, kind):
    guard = running(window, model=False)
    level(window, "clicks")
    step = Action(kind, "Open", 20, 10)
    window.propose(frame(), (step,))
    assert not window.review.approve.isVisible()
    drain(timers)
    guard.send.assert_called_once()


def test_run_automatically_still_asks_before_sensitive_steps(window, timers):
    guard = running(window, model=False)
    level(window, "all")
    f = frame()
    typing = Action("type", "Write", text="Reef")
    window.propose(f, (typing,))
    drain(timers)
    guard.send.assert_called_once_with(f, typing, first=True)
    for risky in (
        Action("hotkey", "Close", keys="alt+f4"),
        Action("press", "Send", key="enter", confirm=True),
        Action("click", "Delete", 3, 4, confirm=True),
    ):
        guard.send.reset_mock()
        window.task = "Save the note"
        window.propose(f, (risky,))
        assert window.review.approve.isVisible()
        assert "send, delete or close" in window.review.warning.text()
        drain(timers)
        guard.send.assert_not_called()
        window.cancel()


def test_sequence_runs_in_order_and_only_checks_the_screen_first(window, timers):
    guard = running(window)
    f = frame()
    steps = (
        Action("click", "Field", 20, 10),
        Action("type", "Name", text="Reef"),
        Action("press", "Save", key="enter"),
    )
    window.observe = Mock()
    window.propose(f, steps)
    assert window.review.approve.text() == "Approve 3 steps"
    shown = window.review.action.text().replace("\n", "")
    assert shown.startswith("1. Click at (20, 10)2. Type")
    window.approve()
    drain(timers)
    assert guard.send.call_args_list == [
        call(f, steps[0], first=True),
        call(f, steps[1], first=False),
        call(f, steps[2], first=False),
    ]
    assert [h["kind"] for h in window.history] == ["click", "type", "press"]
    window.observe.assert_called_once()


def test_open_app_waits_inside_the_sequence(window, timers):
    from scubadive.actions import local

    guard = running(window, "Open Notepad", model=False)
    steps = local("Open Notepad", "control", None, 800, 600)
    window.propose(frame(), steps)
    window.approve()
    drain(timers)
    assert [c.args[1].kind for c in guard.send.call_args_list] == ["press", "type", "press"]
    assert "Input sent" in window.notice.text()


def test_cancel_prevents_scheduled_click(window, timers):
    guard = running(window, model=False)
    level(window, "clicks")
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    assert window.marker.isVisible()
    assert not window.review.approve.isVisible()
    timers.pop(0)()  # The cursor arrives and approval starts the desktop checks.
    window.cancel()
    drain(timers)
    guard.send.assert_not_called()


def test_model_auto_clicks_until_a_non_click_step(window, timers):
    guard = running(window)
    level(window, "clicks")
    f = frame()
    steps = [
        Action("click", "File", 20, 10),
        Action("click", "Save as", 24, 45),
        Action("type", "Write", text="Reef"),
    ]
    window.observe = lambda: window.propose(f, (steps[len(window.history)],))
    window.observe()
    drain(timers)
    assert [c.args for c in guard.send.call_args_list] == [(f, steps[0]), (f, steps[1])]
    assert window.pending == (f, (steps[2],))
    assert window.review.approve.isVisible()


def test_model_steps_obey_step_limit(window, timers):
    guard = running(window)
    level(window, "all")
    window.history = [{}] * (MAX_STEPS - 1)
    window.observe = Mock()
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    drain(timers)
    guard.send.assert_called_once()
    window.observe.assert_not_called()
    assert "limit" in window.notice.text()


def test_auto_click_stops_on_guard_error(window, timers):
    guard = running(window, model=False)
    level(window, "clicks")
    guard.send.side_effect = Problem("The target changed.")
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    drain(timers)
    guard.send.assert_called_once()
    assert window.pending is None
    assert "target changed" in window.notice.text()


def test_takeover_pauses_and_resume_looks_again(window, timers):
    guard = running(window)
    level(window, "all")
    window.history = [{"kind": "click"}]
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    window.interrupt(guard, "input")
    assert window.paused and window.pending is None
    assert window.task == "Save the note" and window.history == [{"kind": "click"}]
    assert window.review.approve.text() == "Resume"
    drain(timers)
    guard.send.assert_not_called()
    guard.close.assert_called_once()  # After the moment allowed for a second Esc.
    window.observe = Mock()
    window.review.approve.click()
    drain(timers)
    window.observe.assert_called_once()
    assert not window.paused


def test_escape_twice_ends_the_dive(window, timers):
    guard = running(window)
    window.session = [{"task": "Earlier", "result": "Done"}]
    window.interrupt(guard, "esc")
    assert window.paused
    window.interrupt(guard, "esc")
    assert not window.paused and window.task is None
    assert window.session == []
    assert "Dive ended" in window.notice.text()


def test_input_from_an_old_guard_is_ignored(window):
    running(window)
    window.interrupt(Mock(), "input")
    assert not window.paused


def test_correction_is_sent_when_resuming(window, timers):
    guard = running(window)
    window.interrupt(guard, "input")
    window.summon()
    assert window.isVisible() and window.go.text() == "Resume"
    window.edit.setText("Use the blue folder instead")
    window.submit()
    assert window.corrections == ["Use the blue folder instead"]
    assert window.context()["corrections"] == ["Use the blue folder instead"]
    assert window.task == "Save the note"
    assert window.isHidden()


def test_dive_remembers_results_for_follow_ups(window, timers):
    running(window, "Find the weather")
    window.propose(frame(), (Action("done", "It is sunny."),))
    assert window.notice.text() == "It is sunny."
    assert window.title.text() == "Anything else?"
    assert window.stop.text() == "End dive" and window.stop.isVisible()
    window.edit.setText("And tomorrow?")
    window.submit()
    assert window.context() == {"earlier": [{"task": "Find the weather", "result": "It is sunny."}]}
    window.cancel()
    window.stop.click()
    assert window.session == [] and "Dive ended" in window.notice.text()
    window.select("guide")
    assert window.title.text() == "What should I point to?"


def test_wait_looks_again_without_sending(window, timers, monkeypatch):
    guard = running(window)
    window.observe = Mock()
    window.propose(frame(), (Action("wait", "Loading"),))
    assert window.pending is None
    drain(timers)
    window.observe.assert_called_once()
    guard.send.assert_not_called()
    assert window.history == [{"kind": "wait", "message": "Loading"}]


def fake_audio(monkeypatch, recorder):
    # Qt Multimedia needs system codecs that headless runners may lack.
    module = types.SimpleNamespace(Recorder=recorder)
    monkeypatch.setitem(sys.modules, "scubadive.audio", module)


def test_push_to_talk_pauses_and_adds_a_correction(window, timers, monkeypatch):
    recorder = Mock()
    recorder.stop.return_value = b"wav"
    fake_audio(monkeypatch, lambda: recorder)
    guard = running(window)
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    window.hold()
    assert window.paused and window.recorder is recorder
    assert window.review.title.text() == "LISTENING"
    window.background = lambda work, callback: callback("Pick the second one")
    window.release()
    assert window.edit.text() == "Pick the second one"
    assert window.paused and window.isVisible()
    window.submit()
    assert window.corrections == ["Pick the second one"] and window.spoken
    guard.send.assert_not_called()


def test_missing_microphone_keeps_the_task_paused(window, timers, monkeypatch):
    def broken():
        raise Problem("No microphone detected.")

    fake_audio(monkeypatch, broken)
    running(window)
    window.hold()
    assert window.paused and window.task == "Save the note"
    assert "microphone" in window.notice.text()


def test_guide_never_sends(window):
    window.select("control")
    level(window, "all")
    window.select("guide")
    window.task = "Show File"
    window.guard = Mock()
    window.propose(frame(), (Action("point", "Look here", 30, 30),))
    assert window.marker.isVisible()
    window.later = lambda ms, fn: None
    window.dispatch(*window.pending)
    window.guard.send.assert_not_called()


def test_guide_advances_when_the_person_clicks_the_marker(window, timers):
    window.provider = Provider("", "model")
    window.select("guide")
    window.task = "Where is Save?"
    window.propose(frame(), (Action("point", "Here", 30, 30),))
    window.observe = Mock()
    window.advance(window.generation - 1)
    assert window.pending
    window.advance(window.generation)
    assert window.pending is None
    drain(timers)
    window.observe.assert_called_once()
    assert window.history[0]["kind"] == "point"


def test_limit(window):
    window.select("guide")
    window.provider = Provider("", "model")
    window.task = "Where is Save?"
    window.history = [{}] * (MAX_STEPS - 1)
    window.later = lambda ms, fn: fn()
    window.dispatch(frame(), (Action("point", "Here", 10, 10),))
    assert "limit" in window.notice.text()


def test_marker_glides_at_the_chosen_speed(window, timers):
    running(window)
    window.speed.setCurrentIndex(window.speed.findData("slow"))
    window.propose(frame(), (Action("click", "Open", 400, 300),))
    assert window.marker.isVisible()
    assert window.marker.animation.duration() == 600
    window.speed.setCurrentIndex(window.speed.findData("fast"))
    assert window.settings.value("control/cursorSpeed") == "fast"


def test_long_text_is_visible_at_review(window):
    running(window, model=False)
    step = Action("type", "Write to the current field", text="W" * 300)
    window.propose(frame(), (step,))
    label = window.review.action
    assert label.text().replace("\n", "") == step.label
    assert label.sizeHint().width() <= label.width()
    assert label.sizeHint().height() <= label.height()


def test_takeover_excludes_the_resized_review_panel(window, app):
    guard = running(window, model=False)
    window.review.present("CONTROL", "Reading the screen…")
    app.processEvents()
    window.propose(frame(), (Action("click", "Choose this", 50, 50),))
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


def test_panel_fits_after_switching_tabs(window, app):
    for mode in ("control", "practice", "guide", "practice", "control"):
        window.select(mode)
        app.processEvents()
        assert window.height() == window.layout().totalHeightForWidth(window.width()), mode


def test_a_stale_screen_looks_again_before_giving_up(window, timers):
    guard = running(window)
    level(window, "all")
    guard.send.side_effect = Stale("Screen or focus changed. Request a new step.")
    f = frame()
    window.observe = lambda: window.propose(f, (Action("click", "Open", 20, 10),))
    window.observe()
    drain(timers)
    assert guard.send.call_count == 3  # The first try and two fresh looks.
    assert window.task is None and "changed" in window.notice.text()
    assert window.history == []


def test_a_fresh_look_resets_the_retry_count(window, timers):
    guard = running(window)
    level(window, "all")
    guard.send.side_effect = [Stale("Moved"), None, Stale("Moved"), None]
    f = frame()
    steps = iter([Action("click", "A", 1, 1)] * 2 + [Action("click", "B", 2, 2)] * 2)
    window.observe = lambda: window.propose(f, (next(steps, Action("done", "All done")),))
    window.observe()
    drain(timers)
    assert guard.send.call_count == 4
    assert window.notice.text() == "All done"


def test_model_sees_the_screen_before_its_last_step(window, timers, monkeypatch):
    running(window)
    frames = [frame(), frame()]
    monkeypatch.setattr("scubadive.desktop.capture", lambda *a, **k: frames.pop(0))
    monkeypatch.setattr("scubadive.desktop.elements", lambda f: [])
    window.background = lambda work, callback: callback(work())
    plan = window.provider = Mock(model="model", is_ollama=False, host="example.org", realtime="")
    plan.plan.return_value = (Action("wait", "Loading"),)
    window.observe()
    first = plan.plan.call_args
    assert first.args[7] is None  # Nothing came before the first look.
    drain(timers)
    second = plan.plan.call_args
    assert second.args[7].startswith(b"\xff\xd8")
    assert second.args[5] == [{"kind": "wait", "message": "Loading"}]


def test_a_screen_that_keeps_changing_is_reported(window, timers, monkeypatch):
    values = iter(range(1000))
    monkeypatch.setattr("scubadive.desktop.sample", lambda: bytes([next(values) * 50 % 250]) * 30)
    window.settle(Mock(), polls=3)
    drain(timers)
    assert window.context() == {"screen": "changing"}


def hands_free(window):
    # The real listener needs Windows speech. Any truthy listener enables spoken replies.
    window.listener = Mock()
    window.speak = Mock()
    return window.speak


def test_hands_free_commands_steer_a_running_task(window, timers):
    guard = running(window)
    spoken = hands_free(window)
    window.propose(frame(), (Action("click", "Open the menu", 20, 10),))
    spoken.assert_called_with("Open the menu Say go ahead, or stop.")
    window.heard_live("Stop.")
    assert window.paused and window.pending is None
    spoken.assert_called_with("Paused.")
    window.observe = Mock()
    window.heard_live("Keep going")
    assert not window.paused
    drain(timers)
    window.observe.assert_called_once()
    window.guard = guard  # A real look would start a new guard.
    window.propose(frame(), (Action("click", "Open the menu", 20, 10),))
    window.heard_live("Go ahead")
    drain(timers)
    guard.send.assert_called_once()


def test_a_spoken_correction_replans_without_pausing(window, timers):
    guard = running(window)
    hands_free(window)
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    window.observe = Mock()
    window.heard_live("Use the second folder")
    assert window.corrections == ["Use the second folder"]
    assert window.pending is None and not window.paused
    drain(timers)
    window.observe.assert_called_once()
    guard.send.assert_not_called()


def test_hands_free_needs_the_wake_word_between_tasks(window, timers):
    window.select("control")
    hands_free(window)
    window.heard_live("What time is the meeting")
    assert window.edit.text() == "" and window.task is None
    window.heard_live("Scuba, open Notepad")
    assert window.edit.text() == "open Notepad" and window.task is None
    window.run_voice.setChecked(True)
    window.heard_live("Scubadive type Hello")
    assert window.task == "type Hello" and window.spoken


def test_hands_free_ignores_its_own_voice_and_can_end(window, timers):
    running(window)
    hands_free(window)
    window.quiet_until = float("inf")
    window.heard_live("Stop")
    assert not window.paused
    window.quiet_until = 0
    window.session = [{"task": "Earlier", "result": "Done"}]
    window.heard_live("End the dive")
    assert window.task is None and window.session == []


def test_pointer_is_returned_after_a_task_but_not_after_a_takeover(window, timers, monkeypatch):
    placed = []
    monkeypatch.setattr("scubadive.desktop.pointer", lambda: (900, 700))
    monkeypatch.setattr("scubadive.desktop.place", placed.append)
    guard = running(window, model=False)
    level(window, "all")
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    drain(timers)
    guard.send.assert_called_once()
    assert placed == [(900, 700)]
    assert "Input sent" in window.notice.text()

    guard = running(window)
    window.propose(frame(), (Action("click", "Open", 20, 10),))
    window.approve()
    timers.pop(0)()  # The click is sent and the pointer is borrowed.
    window.interrupt(guard, "input")
    window.cancel()
    assert placed == [(900, 700)]  # Unchanged: the person has the pointer now.


def test_keyboard_only_tasks_leave_the_pointer_alone(window, timers, monkeypatch):
    placed = []
    monkeypatch.setattr("scubadive.desktop.pointer", lambda: (1, 1))
    monkeypatch.setattr("scubadive.desktop.place", placed.append)
    running(window, model=False)
    level(window, "all")
    window.propose(frame(), (Action("type", "Write", text="Reef"),))
    drain(timers)
    assert placed == []


def test_switching_the_shortcut_is_remembered_and_survives_a_conflict(window):
    hotkey = window.hotkey = Mock(
        choice="ctrl+alt+space", registered=True, label="Ctrl + Alt + Space"
    )
    hotkey.CHOICES = {
        "ctrl+alt+space": (0, "Ctrl + Alt + Space"),
        "ctrl+space": (0, "Ctrl + Space"),
    }

    def bind(choice):
        hotkey.choice = choice
        hotkey.label = hotkey.CHOICES[choice][1]
        return True

    hotkey.bind.side_effect = bind
    window.switch_shortcut()
    assert window.settings.value("general/shortcut") == "ctrl+space"
    assert window.shortcut.text() == "Ctrl + Space" and window.keys() == "Ctrl+Space"
    hotkey.bind.side_effect = [False, True]
    window.switch_shortcut()
    assert "taken" in window.notice.text()
    assert window.settings.value("general/shortcut") == "ctrl+space"


def test_instant_cursor_jumps_to_the_target(window, timers):
    running(window)
    window.speed.setCurrentIndex(window.speed.findData("instant"))
    window.propose(frame(), (Action("click", "Open", 400, 300),))
    assert window.marker.isVisible()
    assert window.cursor_timing() == (0, 30)
