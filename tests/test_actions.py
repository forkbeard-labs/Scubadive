from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtGui import QImage

from scubadive.actions import Action, Problem, local, locate, validate
from scubadive.desktop import Frame


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "click", "x": True, "y": 50},
        {"kind": "click", "x": 100, "y": 1},
        {"kind": "click", "x": 1, "y": -1},
        {"kind": "type", "text": "send\n"},
        {"kind": "type", "text": "a" * 161},
        {"kind": "press", "key": "ctrl+v"},
        {"kind": "press", "key": "enter", "other": "action"},
        {"kind": "scroll", "x": 5, "y": 5, "direction": "left"},
        {"kind": "exec", "text": "print(1)"},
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


def test_local_commands():
    def command(task):
        return local(task, "control", b"", 100, 200)

    assert command("Type Hello!").text == "Hello!"
    assert command("press TAB").key == "tab"
    assert command("scroll down").y == 100
    with pytest.raises(Problem):
        command("Press Delete")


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
    action = local("Click Ocean", "control", small, small.width(), small.height(), text)
    assert 25 <= action.x < 95 and 27 < action.y < 50


def test_text_image_is_bounded():
    from scubadive.desktop import TEXT_SIZE, text_image

    huge = QImage(3840 * 2, 2160 * 2, QImage.Format_RGB32)
    assert text_image(huge, 1.0).width() == TEXT_SIZE
    assert text_image(huge, 2.0).width() == TEXT_SIZE
    normal = QImage(1920, 1080, QImage.Format_RGB32)
    assert text_image(normal, 1.0).size() == normal.size()
