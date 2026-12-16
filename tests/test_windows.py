import ctypes
import sys
from unittest.mock import Mock

import pytest

from scubadive import windows
from scubadive.actions import Action, Problem


def test_windows_input_layout():
    assert ctypes.sizeof(windows.Input) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
    key = windows.inputs(Action("press", "Go down", key="down"))
    assert [k.payload.keyboard.flags for k in key] == [1, 3]
    wheel = windows.inputs(Action("scroll", "Read", direction="down"))
    assert ctypes.c_int32(wheel[0].payload.mouse.data).value == -360
    events = windows.inputs(Action("type", "Text", text="A🐳"))
    assert [k.payload.keyboard.flags for k in events] == [4, 6] * 3
    assert [k.payload.keyboard.scan for k in events[::2]] == [65, 0xD83D, 0xDC33]


def test_blocked_input(monkeypatch):
    dll = Mock()
    monkeypatch.setattr(ctypes, "windll", dll, raising=False)
    dll.user32.SetCursorPos.return_value = True
    dll.user32.SendInput.return_value = 0
    with pytest.raises(Problem, match="Windows blocked"):
        windows.send(Action("click", "Click", 5, 6), (10, 12))
    dll.user32.SetCursorPos.assert_called_once_with(10, 12)


@pytest.mark.skipif(sys.platform != "win32", reason="Requires the Windows OCR runtime")
def test_windows_ocr(app):
    from PySide6.QtGui import QColor, QFont, QImage, QPainter

    from scubadive.desktop import Frame

    image = QImage(600, 200, QImage.Format_RGB32)
    image.fill(QColor("white"))
    p = QPainter(image)
    p.setPen(QColor("black"))
    p.setFont(QFont("Arial", 24))
    p.drawText(50, 100, "Ocean")
    p.end()
    from scubadive.desktop import pixels

    assert pixels(image.convertToFormat(QImage.Format_Grayscale8)).count(0) > 100, (
        "Test label was not drawn"
    )
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor() as pool:
        try:
            rows = pool.submit(windows.read_words, Frame(image, 600, 200, None).jpeg()).result(
                timeout=10
            )
        except Problem as e:
            pytest.skip(str(e))
    assert "Ocean" in [word[1] for word in rows]
