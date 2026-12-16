import ctypes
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
