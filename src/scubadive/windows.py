"""Windows integration. Imported lazily so practice never needs desktop access."""

import asyncio
import ctypes
import os
import subprocess
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter
from PySide6.QtGui import QImage

from .actions import Problem


class Hotkey(QAbstractNativeEventFilter):
    """Reserve Ctrl+Alt+Space on the GUI thread without a persistent key listener."""

    ID = 0x5344

    def __init__(self, app, callback):
        super().__init__()
        self.callback = callback
        self.registered = bool(ctypes.windll.user32.RegisterHotKey(None, self.ID, 0x4003, 0x20))
        if self.registered:
            app.installNativeEventFilter(self)
            app.aboutToQuit.connect(self.unregister)

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == self.ID:
                self.callback()
                return True, 0
        return False, 0

    def unregister(self):
        ctypes.windll.user32.UnregisterHotKey(None, self.ID)


def foreground():
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user.GetForegroundWindow()
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    if not hwnd or not pid.value or pid.value == os.getpid():
        raise Problem("Focus the target application during the countdown.")
    user.MonitorFromWindow.restype = wintypes.HANDLE
    user.MonitorFromPoint.restype = wintypes.HANDLE
    primary = user.MonitorFromPoint(wintypes.POINT(0, 0), 1)
    if not primary or user.MonitorFromWindow(wintypes.HWND(hwnd), 0) != primary:
        raise Problem("Move the focused window onto your primary display.")
    if any(user.GetAsyncKeyState(key) & 0x8000 for key in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
        raise Problem("Release modifier keys and try again.")
    return hwnd, pid.value


# Win32 INPUT is a tagged union. Include the mouse variant for correct size on x64.
class Mouse(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("data", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("extra", ctypes.c_size_t),
    ]


class Keyboard(ctypes.Structure):
    _fields_ = [
        ("vk", ctypes.c_uint16),
        ("scan", ctypes.c_uint16),
        ("flags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("extra", ctypes.c_size_t),
    ]


class Payload(ctypes.Union):
    _fields_ = [("mouse", Mouse), ("keyboard", Keyboard)]


class Input(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_uint32), ("payload", Payload)]


def inputs(action):
    if action.kind == "click":
        return [Input(0, Payload(mouse=Mouse(flags=flag))) for flag in (2, 4)]
    if action.kind == "scroll":
        delta = 360 if action.direction == "up" else -360
        return [Input(0, Payload(mouse=Mouse(data=delta, flags=0x0800)))]
    if action.kind == "press":
        vk = {
            "enter": 13,
            "space": 32,
            "tab": 9,
            "esc": 27,
            "backspace": 8,
            "left": 37,
            "up": 38,
            "right": 39,
            "down": 40,
        }[action.key]
        return [
            Input(1, Payload(keyboard=Keyboard(vk, 0, flag | int(37 <= vk <= 40))))
            for flag in (0, 2)
        ]
    if action.kind == "type":
        raw = action.text.encode("utf-16-le")
        return [
            Input(1, Payload(keyboard=Keyboard(0, int.from_bytes(raw[i : i + 2], "little"), flag)))
            for i in range(0, len(raw), 2)
            for flag in (4, 6)
        ]
    raise Problem("Unsupported input.")


def send(action, point):
    user = ctypes.windll.user32
    events = inputs(action)
    if point is not None and not user.SetCursorPos(*point):
        raise Problem("Windows blocked cursor movement.")
    sent = user.SendInput(len(events), (Input * len(events))(*events), ctypes.sizeof(Input))
    if sent != len(events):
        raise Problem("Windows blocked some input. Check the target and avoid elevated apps.")


def read_words(jpeg):
    from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine

    from .desktop import pixels

    async def recognize():
        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise Problem("Install OCR for a preferred language in Windows Settings.")
        image = QImage.fromData(jpeg).convertToFormat(QImage.Format_Grayscale8)
        bitmap = SoftwareBitmap.create_copy_from_buffer(
            pixels(image), BitmapPixelFormat.GRAY8, image.width(), image.height()
        )
        result = await engine.recognize_async(bitmap)
        rows = []
        for i, line in enumerate(result.lines):
            for word in line.words:
                rect = word.bounding_rect
                rows.append(
                    (
                        i,
                        word.text,
                        round(rect.x),
                        round(rect.y),
                        round(rect.width),
                        round(rect.height),
                    )
                )
        return rows

    init_apartment(ApartmentType.MULTI_THREADED)
    try:
        return asyncio.run(recognize())
    finally:
        uninit_apartment()


# Static script only. The recording is binary stdin and never part of a command.
DICTATE = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$audio = [IO.MemoryStream]::new()
[Console]::OpenStandardInput().CopyTo($audio)
$audio.Position = 0
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
$engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
$engine.SetInputToWaveStream($audio)
$result = $engine.Recognize()
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
if ($result) { [Console]::Write($result.Text) }
$engine.Dispose()
"""


def transcribe(wav):
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run(
            [str(shell), "-NoProfile", "-NonInteractive", "-Command", DICTATE],
            input=wav,
            capture_output=True,
            check=True,
            timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as e:
        raise Problem("Check the Windows speech language pack or type a request.") from e
    text = result.stdout.decode("utf-8").strip()
    if not 0 < len(text) <= 500:
        raise Problem("No clear speech. Try recording a short phrase.")
    return text
