from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtGui import QImage

from scubadive.actions import Action, Problem, local, locate, parse, validate
from scubadive.desktop import Frame


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "click", "x": True, "y": 50},
        {"kind": "click", "x": 100, "y": 1},
        {"kind": "click", "x": 1, "y": -1},
        {"kind": "type", "text": "send\n"},
        {"kind": "type", "text": "a" * 301},
        {"kind": "press", "key": "ctrl+v"},
        {"kind": "press", "key": "f13"},
        {"kind": "press", "key": "enter", "other": "action"},
        {"kind": "scroll", "x": 5, "y": 5, "direction": "left"},
        {"kind": "exec", "text": "print(1)"},
        {"kind": "hotkey", "keys": "s"},
        {"kind": "hotkey", "keys": "ctrl"},
        {"kind": "hotkey", "keys": "ctrl+ctrl+s"},
        {"kind": "hotkey", "keys": "ctrl+s+v"},
        {"kind": "hotkey", "keys": "win+r"},
        {"kind": "hotkey", "keys": "Windows+R"},
        {"kind": "hotkey", "keys": "ctrl+shift+escape"},
        {"kind": "hotkey", "keys": ["ctrl", "s"]},
        {"kind": "drag", "x": 1, "y": 1, "to_x": 5},
        {"kind": "drag", "x": 1, "y": 1, "to_x": 5, "to_y": 100},
        {"kind": "double_click", "x": 1},
        {"kind": "click", "x": 1, "y": 1, "confirm": "yes"},
        {"kind": "done", "confirm": "no"},
        {"kind": "wait", "seconds": 5},
    ],
)
def test_bad_action(fields):
    with pytest.raises(Problem):
        validate({**fields, "message": "Do it"}, "control", 100, 100)


def test_guide():
    action = {"x": 0, "y": 1, "message": "Choose this."}
    with pytest.raises(Problem):
        validate({**action, "kind": "click"}, "guide", 100, 100)
    assert validate({**action, "kind": "point"}, "guide", 100, 100).kind == "point"


def test_words_need_unique_label_on_one_line():
    rows = [(1, "Save", 12, 10, 40, 20), (1, "As…", 54, 10, 30, 20), (2, "Save", 0, 40, 40, 20)]
    assert locate(rows, "save as") == (48, 20)
    for q in ("Save", "As Save", "Sav"):
        with pytest.raises(Problem):
            locate(rows, q)


@pytest.mark.parametrize(
    ("keys", "canonical", "sensitive"),
    [
        ("Control+Shift+t", "ctrl+shift+t", False),
        ("shift+ctrl+T", "ctrl+shift+t", False),
        ("ctrl++", "ctrl+plus", False),
        ("Ctrl + Page Down", "ctrl+pagedown", False),
        ("alt+F4", "alt+f4", True),
        ("Shift+Del", "shift+delete", True),
        ("ctrl+enter", "ctrl+enter", True),
        ("win+e", "win+e", False),
    ],
)
def test_shortcuts(keys, canonical, sensitive):
    action = validate({"kind": "hotkey", "keys": keys, "message": "Go"}, "control", 10, 10)
    assert action.keys == canonical
    assert action.sensitive is sensitive
    assert action.label.startswith("Press ")
    # The canonical form must survive the round trip through the history check.
    assert validate(action.history(), "control", 10, 10) == action


def test_confirm_flag_marks_a_step_for_review():
    data = {"kind": "click", "x": 1, "y": 2, "message": "Send", "confirm": True}
    action = validate(data, "control", 10, 10)
    assert action.sensitive
    assert action.history()["confirm"] is True
    quiet = validate({**data, "confirm": False}, "control", 10, 10)
    assert not quiet.sensitive and "confirm" not in quiet.history()
    done = validate({"kind": "done", "message": "Saved", "confirm": True}, "control", 10, 10)
    assert not done.sensitive


def test_new_pointer_actions():
    drag = validate(
        {"kind": "drag", "x": 1, "y": 2, "to_x": 8, "to_y": 9, "message": "Move"},
        "control",
        10,
        10,
    )
    assert drag.points == ((1, 2), (8, 9))
    assert drag.label == "Drag from (1, 2) to (8, 9)"
    double = validate({"kind": "double_click", "x": 3, "y": 4, "message": "Open"}, "control", 9, 9)
    assert double.label == "Double-click at (3, 4)"
    assert validate(
        {"kind": "press", "key": "Escape", "message": "Close"}, "control", 9, 9
    ).key == ("esc")


def test_sequences():
    click = {"kind": "click", "x": 1, "y": 1, "message": "Field"}
    typing = {"kind": "type", "text": "Reef", "message": "Name"}
    enter = {"kind": "press", "key": "enter", "message": "Save"}
    steps = parse({"steps": [click, typing, enter]}, "control", 10, 10)
    assert [a.kind for a in steps] == ["click", "type", "press"]
    assert parse(click, "control", 10, 10)[0].kind == "click"
    assert len(parse({"steps": [click, typing], "message": "Name it"}, "control", 10, 10)) == 2
    for bad in (
        {"steps": []},
        {"steps": [click, typing, enter, enter]},
        {"steps": [typing, click]},
        {"steps": [typing, {"kind": "done", "message": "Saved"}]},
        {"steps": [click], "note": "extra"},
        {"steps": "click"},
    ):
        with pytest.raises(Problem):
            parse(bad, "control", 10, 10)
    with pytest.raises(Problem):
        parse({"steps": [{"kind": "point", "x": 1, "y": 1, "message": "Here"}]}, "guide", 10, 10)


def test_local_commands():
    def command(task):
        (action,) = local(task, "control", b"", 100, 200)
        return action

    assert command("Type Hello!").text == "Hello!"
    assert command("press TAB").key == "tab"
    assert command("Press Delete").key == "delete"
    assert command("Press Ctrl+S").keys == "ctrl+s"
    assert command("scroll down").y == 100
    assert [a.kind for a in local("Open Notepad", "control", b"", 100, 200)] == [
        "press",
        "wait",
        "type",
        "press",
    ]
    for bad in ("Press F13", "Press Win+R", "Jump around"):
        with pytest.raises(Problem):
            command(bad)


def test_frame_coordinates_and_staleness():
    image = QImage(960, 540, QImage.Format_RGB32)
    image.fill(0)
    f = Frame(image, 1920, 1080, (10, 4))
    click = Action("click", "Here", 959, 539)
    assert f.target(click) == (1919, 1079)
    assert f.jpeg().startswith(b"\xff\xd8")
    f.check(f, click)
    with pytest.raises(Problem, match="focus"):
        f.check(replace(f, focus=(20, 4)), click)
    changed = image.copy()
    for i in range(950, 960):
        for j in range(530, 540):
            changed.setPixel(i, j, 0xFFFFFF)
    with pytest.raises(Problem, match="target"):
        f.check(replace(f, image=changed), click)
    changed.fill(0xFFFFFF)
    with pytest.raises(Problem, match="Screen"):
        f.check(replace(f, image=changed), Action("press", "Enter", key="enter"))


def test_drag_checks_both_ends():
    image = QImage(200, 100, QImage.Format_RGB32)
    image.fill(0)
    f = Frame(image, 400, 200, 1)
    drag = Action("drag", "Move", 10, 10, to_x=180, to_y=80)
    assert f.targets(drag) == ((21, 21), (361, 161))
    moved = image.copy()
    for i in range(175, 186):
        for j in range(75, 86):
            moved.setPixel(i, j, 0xFFFFFF)
    with pytest.raises(Problem, match="target"):
        f.check(replace(f, image=moved), drag)


@pytest.mark.parametrize("fmt", [QImage.Format_Grayscale8, QImage.Format_RGB888])
def test_ignore_padding_in_odd_width_images(fmt):
    from scubadive.desktop import pixels

    image = QImage(23, 10, fmt)
    image.fill(0)
    stride = image.bytesPerLine()
    for i in range(1, image.height() + 1):
        image.bits()[stride * i - 1] = 255
    assert pixels(image) == bytes(23 * 10 * image.depth() // 8)


def test_local_ocr():
    from scubadive.actions import find_label

    # Use identical input even when the headless Qt plugin lacks system fonts.
    image = QImage(str(Path(__file__).parent / "fixtures" / "ocean.png"))
    assert not image.isNull()
    x, y = find_label(image, "Ocean")
    assert 50 <= x < 190 and 55 < y < 100
    with pytest.raises(Problem, match="0 matches"):
        find_label(image, "River")


def test_ocr_uses_logical_resolution_and_maps_back():
    from scubadive.desktop import text_image

    ocean = QImage(str(Path(__file__).parent / "fixtures" / "ocean.png"))
    # A 200% display: the raw capture is twice the logical size, the model image is smaller.
    raw = ocean.scaled(ocean.width() * 2, ocean.height() * 2)
    text = text_image(raw, 2.0)
    assert text.size() == ocean.size()
    small = raw.scaled(ocean.width() // 2, ocean.height() // 2)
    (action,) = local("Click Ocean", "control", small, small.width(), small.height(), text)
    assert 25 <= action.x < 95 and 27 < action.y < 50
    (double,) = local("Double click Ocean", "control", small, small.width(), small.height(), text)
    assert double.kind == "double_click" and (double.x, double.y) == (action.x, action.y)
    (right,) = local("right-click Ocean", "control", small, small.width(), small.height(), text)
    assert right.kind == "right_click"


def test_text_image_is_bounded():
    from scubadive.desktop import TEXT_SIZE, text_image

    huge = QImage(3840 * 2, 2160 * 2, QImage.Format_RGB32)
    assert text_image(huge, 1.0).width() == TEXT_SIZE
    assert text_image(huge, 2.0).width() == TEXT_SIZE
    normal = QImage(1920, 1080, QImage.Format_RGB32)
    assert text_image(normal, 1.0).size() == normal.size()


def test_guard_reports_takeover_reasons(monkeypatch):
    import sys
    import types

    from scubadive import desktop

    made = {}

    class Listener:
        def __init__(self, **callbacks):
            made.update(callbacks)

        def start(self):
            pass

        def stop(self):
            pass

        def is_alive(self):
            return True

    esc = object()
    fake = types.SimpleNamespace(
        keyboard=types.SimpleNamespace(Listener=Listener, Key=types.SimpleNamespace(esc=esc)),
        mouse=types.SimpleNamespace(Listener=Listener),
    )
    monkeypatch.setitem(sys.modules, "pynput", fake)
    reasons = []
    guard = desktop.Guard(lambda g, reason: reasons.append((g, reason)))
    made["on_move"](10, 10)
    made["on_move"](20, 20)
    assert reasons == []  # Small travel is not a takeover.
    guard.sending = True
    made["on_move"](500, 500)
    guard.sending = False
    made["on_move"](505, 505, True)
    assert reasons == []  # Our own and injected movement never counts.
    made["on_move"](10, 10)
    made["on_move"](60, 60)
    assert reasons == [(guard, "input")]
    made["on_press"](object())
    assert len(reasons) == 1  # Only Escape is reported after the first stop.
    made["on_press"](esc)
    assert reasons[-1] == (guard, "esc")


def test_accessible_names_come_before_ocr():
    menu = {"name": "File", "role": "menu item", "x": 12, "y": 8}
    # No image at all: the accessible name must be enough.
    (click,) = local("Click file", "control", None, 100, 100, elements=[menu])
    assert (click.x, click.y) == (12, 8)
    inner = {"name": "File", "role": "text", "x": 14, "y": 9}
    (point,) = local("Show File", "guide", None, 100, 100, elements=[menu, inner])
    assert (point.x, point.y) == (12, 8)
    other = {"name": "File", "role": "button", "x": 80, "y": 60}
    with pytest.raises(Problem, match="2 controls"):
        local("Click File", "control", None, 100, 100, elements=[menu, other])
    save_as = {"name": "Save As...", "role": "menu item", "x": 30, "y": 40}
    (click,) = local("Click save as", "control", None, 100, 100, elements=[save_as])
    assert (click.x, click.y) == (30, 40)
