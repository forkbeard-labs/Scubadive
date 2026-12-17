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
        windows.send(Action("click", "Click", 5, 6), ((10, 12),))
    dll.user32.SetCursorPos.assert_called_once_with(10, 12)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows speech recognition only")
def test_windows_dictation(tmp_path):
    import subprocess

    audio = tmp_path / "sample.wav"
    synthesize = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$voice.SetOutputToWaveFile('sample.wav')
$voice.Speak('Hello world')
$voice.Dispose()
"""
    subprocess.run(
        ["powershell.exe", "-NonInteractive", "-NoProfile", "-Command", synthesize],
        cwd=tmp_path,
        timeout=30,
        check=True,
    )
    text = windows.transcribe(audio.read_bytes())
    assert "hello" in text.lower()


def test_shortcut_and_button_inputs():
    save = windows.inputs(Action("hotkey", "Save", keys="ctrl+shift+s"))
    assert [k.payload.keyboard.vk for k in save] == [0x11, 0x10, 0x53, 0x53, 0x10, 0x11]
    assert [k.payload.keyboard.flags for k in save] == [0, 0, 0, 2, 2, 2]
    start = windows.inputs(Action("press", "Start", key="win"))
    assert [(k.payload.keyboard.vk, k.payload.keyboard.flags) for k in start] == [
        (0x5B, 1),
        (0x5B, 3),
    ]
    f5 = windows.inputs(Action("hotkey", "Reload", keys="ctrl+f5"))
    assert [k.payload.keyboard.vk for k in f5] == [0x11, 0x74, 0x74, 0x11]
    double = windows.inputs(Action("double_click", "Open", 1, 1))
    assert [m.payload.mouse.flags for m in double] == [2, 4, 2, 4]
    right = windows.inputs(Action("right_click", "Menu", 1, 1))
    assert [m.payload.mouse.flags for m in right] == [8, 16]


def test_drag_moves_in_steps_and_always_releases(monkeypatch):
    dll = Mock()
    monkeypatch.setattr(ctypes, "windll", dll, raising=False)
    monkeypatch.setattr("time.sleep", lambda s: None)
    dll.user32.SetCursorPos.return_value = True
    sent = []

    def send_input(count, events, size):
        sent.extend(events[i].payload.mouse.flags for i in range(count))
        return 0 if len(sent) == 3 else count

    dll.user32.SendInput.side_effect = send_input
    with pytest.raises(Problem):
        windows.send(Action("drag", "Move", 1, 1, to_x=5, to_y=5), ((10, 10), (100, 40)))
    # A blocked move must still release the button.
    assert sent[0] == 2 and sent[-1] == 4
    dll.user32.SetCursorPos.assert_any_call(10, 10)


def test_hotkey_tap_and_hold(monkeypatch):
    dll = Mock()
    monkeypatch.setattr(ctypes, "windll", dll, raising=False)
    dll.user32.RegisterHotKey.return_value = 1
    clock = [100.0]
    monkeypatch.setattr(windows.time, "monotonic", lambda: clock[0])
    tap, hold, release = Mock(), Mock(), Mock()
    hotkey = windows.Hotkey(Mock(), tap, hold, release)
    down = dll.user32.GetAsyncKeyState

    down.return_value = 0x8000
    hotkey.pressed()
    clock[0] += 0.1
    hotkey.poll()
    down.return_value = 0
    hotkey.poll()
    tap.assert_called_once()
    hold.assert_not_called()

    down.return_value = 0x8000
    hotkey.pressed()
    clock[0] += 0.5
    hotkey.poll()
    hold.assert_called_once()
    hotkey.poll()
    hold.assert_called_once()
    down.return_value = 0
    hotkey.poll()
    release.assert_called_once()
    tap.assert_called_once()


def test_speech_output_sends_text_on_stdin(monkeypatch):
    started = {}

    class Process:
        def __init__(self, args, **kwargs):
            started["args"] = args
            self.stdin = Mock()

    monkeypatch.setenv("SystemRoot", "C:/Windows")
    monkeypatch.setattr(windows.subprocess, "Popen", Process)
    process = windows.speak("Café saved")
    assert "Café saved" not in " ".join(started["args"])
    process.stdin.write.assert_called_once_with("Café saved".encode())
    process.stdin.close.assert_called_once()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows speech output only")
def test_windows_speech_output_runs():
    import subprocess

    result = subprocess.run(
        [str(windows.powershell()), "-NoProfile", "-NonInteractive", "-Command", windows.SPEAK],
        input="Hello from Scubadive".encode(),
        capture_output=True,
        timeout=60,
    )
    # Exit code 3 means the runner has no audio output. The script itself loaded.
    assert result.returncode in (0, 3), result.stderr.decode(errors="replace")


READ_ELEMENTS = """
import ctypes, json
from scubadive import access
taskbar = ctypes.windll.user32.FindWindowW("Shell_TrayWnd", None)
found = access.elements(10000, 10000, taskbar)
print(json.dumps({"found": found, "error": access.LAST_ERROR}))
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows UI Automation only")
def test_accessibility_reads_the_taskbar_from_a_plain_process():
    """Reading Qt windows by name is covered by tools/desktop_smoke.py on a real desktop."""
    import json
    import subprocess

    reader = subprocess.run(
        [sys.executable, "-c", READ_ELEMENTS], capture_output=True, text=True, timeout=60
    )
    result = json.loads(reader.stdout or "{}")
    buttons = [e for e in result.get("found", []) if e["role"] == "button"]
    assert buttons, (result, reader.stderr[-800:])
    assert all(isinstance(e["x"], int) and isinstance(e["y"], int) for e in buttons)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows speech recognition only")
def test_hands_free_listener_hears_a_phrase(tmp_path):
    import os
    import subprocess

    audio = tmp_path / "phrase.wav"
    synthesize = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$voice.SetOutputToWaveFile('phrase.wav')
$voice.Speak('Hello world')
$voice.Dispose()
"""
    subprocess.run(
        [str(windows.powershell()), "-NonInteractive", "-NoProfile", "-Command", synthesize],
        cwd=tmp_path,
        timeout=30,
        check=True,
    )
    result = subprocess.run(
        [str(windows.powershell()), "-NoProfile", "-NonInteractive", "-Command", windows.LISTEN],
        env={**os.environ, "SCUBADIVE_LISTEN_WAV": str(audio)},
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")[-800:]
    assert "hello" in result.stdout.decode("utf-8").lower()


def test_shortcut_can_switch_to_ctrl_space(monkeypatch):
    dll = Mock()
    monkeypatch.setattr(ctypes, "windll", dll, raising=False)
    dll.user32.RegisterHotKey.return_value = 1
    hotkey = windows.Hotkey(Mock(), Mock(), Mock(), Mock())
    assert hotkey.label == "Ctrl + Alt + Space"
    assert dll.user32.RegisterHotKey.call_args.args[2:] == (0x4003, 0x20)
    assert hotkey.bind("ctrl+space")
    dll.user32.UnregisterHotKey.assert_called_once()
    assert dll.user32.RegisterHotKey.call_args.args[2:] == (0x4002, 0x20)
    assert hotkey.label == "Ctrl + Space"
    dll.user32.RegisterHotKey.return_value = 0
    assert not hotkey.bind("ctrl+alt+space")
    assert hotkey.label == "Shortcut busy"
