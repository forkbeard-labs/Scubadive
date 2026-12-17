"""Windows integration. Imported lazily so practice never needs desktop access."""

import ctypes
import os
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QProcess, QTimer, Signal

from .actions import Problem


class Hotkey(QAbstractNativeEventFilter):
    """Reserve the launch shortcut on the GUI thread without a persistent key listener.

    A tap calls `tap` on release. Holding Space for HOLD seconds calls `hold`, then
    `release` when Space comes up, for push-to-talk.
    """

    ID = 0x5344
    HOLD = 0.35
    # MOD_NOREPEAT with Ctrl and Alt, or with Ctrl alone as in Skydive.
    CHOICES = {
        "ctrl+alt+space": (0x4003, "Ctrl + Alt + Space"),
        "ctrl+space": (0x4002, "Ctrl + Space"),
    }

    def __init__(self, app, tap, hold=None, release=None, choice="ctrl+alt+space"):
        super().__init__()
        self.tap, self.hold, self.release = tap, hold, release
        self.started = None
        self.holding = False
        self.timer = QTimer()
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.poll)
        self.registered = False
        self.choice = choice
        app.installNativeEventFilter(self)
        app.aboutToQuit.connect(self.unregister)
        self.bind(choice)

    def bind(self, choice):
        """Switch shortcuts. Returns False if another program already owns it."""
        user = ctypes.windll.user32
        if self.registered:
            user.UnregisterHotKey(None, self.ID)
        modifiers = self.CHOICES.get(choice, self.CHOICES["ctrl+alt+space"])[0]
        self.registered = bool(user.RegisterHotKey(None, self.ID, modifiers, 0x20))
        self.choice = choice
        return self.registered

    @property
    def label(self):
        return self.CHOICES[self.choice][1] if self.registered else "Shortcut busy"

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == self.ID:
                self.pressed()
                return True, 0
        return False, 0

    def pressed(self):
        if self.hold is None:
            self.tap()
        elif not self.timer.isActive():
            self.started = time.monotonic()
            self.holding = False
            self.timer.start()

    def poll(self):
        down = bool(ctypes.windll.user32.GetAsyncKeyState(0x20) & 0x8000)
        if down and not self.holding and time.monotonic() - self.started >= self.HOLD:
            self.holding = True
            self.hold()
        elif not down:
            self.timer.stop()
            (self.release if self.holding else self.tap)()

    def unregister(self):
        self.timer.stop()
        if self.registered:
            ctypes.windll.user32.UnregisterHotKey(None, self.ID)
            self.registered = False


def foreground():
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user.GetForegroundWindow()
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    if not hwnd or not pid.value or pid.value == os.getpid():
        raise Problem("Focus the target application during the countdown.")
    user.MonitorFromWindow.restype = wintypes.HANDLE
    if not user.MonitorFromWindow(wintypes.HWND(hwnd), 0):
        raise Problem("Move the focused window onto a display.")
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


VK = {
    "enter": 0x0D,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "esc": 0x1B,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "win": 0x5B,
    "ctrl": 0x11,
    "alt": 0x12,
    "shift": 0x10,
    "plus": 0xBB,
    "minus": 0xBD,
    **{f"f{n}": 0x6F + n for n in range(1, 13)},
}
# These keys share scan codes with the numeric keypad unless marked as extended.
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2E, 0x5B}
BUTTONS = {
    "click": (2, 4),
    "double_click": (2, 4, 2, 4),
    "right_click": (8, 16),
}


def vk(name):
    return VK[name] if name in VK else ord(name.upper())


def keys(names):
    """Press in order, release in reverse, as a person would for a shortcut."""
    codes = [vk(name) for name in names]

    def event(code, up):
        flags = (2 if up else 0) | int(code in EXTENDED)
        return Input(1, Payload(keyboard=Keyboard(code, 0, flags)))

    return [event(c, False) for c in codes] + [event(c, True) for c in reversed(codes)]


def inputs(action):
    if action.kind in BUTTONS:
        return [Input(0, Payload(mouse=Mouse(flags=flag))) for flag in BUTTONS[action.kind]]
    if action.kind == "scroll":
        delta = 360 if action.direction == "up" else -360
        return [Input(0, Payload(mouse=Mouse(data=delta, flags=0x0800)))]
    if action.kind == "press":
        return keys([action.key])
    if action.kind == "hotkey":
        return keys(action.keys.split("+"))
    if action.kind == "type":
        raw = action.text.encode("utf-16-le")
        return [
            Input(1, Payload(keyboard=Keyboard(0, int.from_bytes(raw[i : i + 2], "little"), flag)))
            for i in range(0, len(raw), 2)
            for flag in (4, 6)
        ]
    raise Problem("Unsupported input.")


def submit(events):
    user = ctypes.windll.user32
    sent = user.SendInput(len(events), (Input * len(events))(*events), ctypes.sizeof(Input))
    if sent != len(events):
        raise Problem("Windows blocked some input. Check the target and avoid elevated apps.")


def drag(start, end):
    import time

    user = ctypes.windll.user32
    if not user.SetCursorPos(*start):
        raise Problem("Windows blocked cursor movement.")
    submit([Input(0, Payload(mouse=Mouse(flags=2)))])
    try:
        # Move in small steps so applications see a drag, not a jump.
        for i in range(1, 16):
            time.sleep(0.015)
            x = start[0] + (end[0] - start[0]) * i // 15
            y = start[1] + (end[1] - start[1]) * i // 15
            user.SetCursorPos(x, y)
            submit([Input(0, Payload(mouse=Mouse(flags=1)))])
    finally:
        submit([Input(0, Payload(mouse=Mouse(flags=4)))])


def send(action, points):
    if action.kind == "drag":
        drag(*points)
        return
    if points and not ctypes.windll.user32.SetCursorPos(*points[0]):
        raise Problem("Windows blocked cursor movement.")
    submit(inputs(action))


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
    try:
        result = subprocess.run(
            [str(powershell()), "-NoProfile", "-NonInteractive", "-Command", DICTATE],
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


# Static script only. The answer arrives as UTF-8 on stdin and is never part of a command.
SPEAK = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$reader = [IO.StreamReader]::new([Console]::OpenStandardInput(), [Text.UTF8Encoding]::new($false))
$text = $reader.ReadToEnd()
$voice = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $voice.SetOutputToDefaultAudioDevice()
    $voice.Speak($text)
} catch { exit 3 } finally { $voice.Dispose() }
"""


def powershell():
    return Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def speak(text):
    """Read a short answer aloud with the offline Windows voice. Returns the process."""
    try:
        process = subprocess.Popen(
            [str(powershell()), "-NoProfile", "-NonInteractive", "-Command", SPEAK],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        process.stdin.write(text[:500].encode("utf-8"))
        process.stdin.close()
    except (OSError, KeyError) as e:
        raise Problem("Windows speech output is unavailable.") from e
    return process


# Static script only. Recognized phrases come back one per line as UTF-8. Tests can
# point SCUBADIVE_LISTEN_WAV at a recording instead of the microphone.
LISTEN = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$out = [IO.StreamWriter]::new([Console]::OpenStandardOutput(), [Text.UTF8Encoding]::new($false))
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
$engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
$file = $env:SCUBADIVE_LISTEN_WAV
if ($file) { $engine.SetInputToWaveFile($file) }
else { try { $engine.SetInputToDefaultAudioDevice() } catch { exit 3 } }
while ($true) {
    # The recognizer throws once its input ends, such as a recording or a removed mic.
    try { $result = $engine.Recognize([TimeSpan]::FromSeconds(10)) }
    catch { if ($file) { break } else { exit 3 } }
    if ($result -and $result.Confidence -ge 0.4) {
        $out.WriteLine($result.Text)
        $out.Flush()
    } elseif ($file) { break }
}
$engine.Dispose()
"""


class Listener(QObject):
    """Keep listening with the offline Windows recognizer. Emits each phrase heard."""

    heard = Signal(str)
    failed = Signal()

    def __init__(self):
        super().__init__()
        self.process = QProcess()
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(lambda code, status: self.failed.emit() if code else None)

    def start(self):
        if self.process.state() == QProcess.NotRunning:
            args = ["-NoProfile", "-NonInteractive", "-Command", LISTEN]
            self.process.start(str(powershell()), args)

    def read(self):
        while self.process.canReadLine():
            text = " ".join(bytes(self.process.readLine()).decode("utf-8", "replace").split())
            if 0 < len(text) <= 500:
                self.heard.emit(text)

    def stop(self):
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(2000)
