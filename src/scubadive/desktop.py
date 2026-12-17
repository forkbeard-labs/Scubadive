"""Primary screen capture, approval checks, and the live input boundary."""

import sys
from dataclasses import dataclass
from threading import Event

from PySide6.QtCore import QBuffer, QIODevice, QRect, Qt
from PySide6.QtGui import QGuiApplication, QImage

from .actions import Problem, validate


def pixels(image):
    """Return just the pixels. Qt may leave uninitialized padding at the end of rows."""
    width = image.width() * image.depth() // 8
    stride = image.bytesPerLine()
    data = image.constBits()
    if stride == width:
        return bytes(data)
    return b"".join(data[i : i + width] for i in range(0, len(data), stride))


def thumbnail(image):
    # Downsample before comparing so small animations and blinking carets are tolerable.
    thumb = image.scaledToWidth(min(320, image.width()), Qt.SmoothTransformation)
    return pixels(thumb.convertToFormat(QImage.Format_RGB888))


def differs(first, second, tolerance):
    if len(first) != len(second):
        return True
    return sum(abs(i - j) > 24 for i, j in zip(first, second)) > len(first) * tolerance


def changed(a, b, tolerance):
    return differs(thumbnail(a), thumbnail(b), tolerance)


@dataclass
class Frame:
    image: QImage
    width: int
    height: int
    focus: object
    # Logical-resolution copy for text recognition. Downscaling a high-DPI screen to the
    # model size leaves UI text too small for Tesseract.
    text: QImage | None = None

    def jpeg(self):
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        # Quality 75 is about a third smaller than 90 with no visible loss on UI text.
        if not self.image.save(buf, "JPEG", 75):
            raise Problem("Could not encode the screen.")
        return bytes(buf.data())

    def target(self, action):
        if action.x is None:
            return None
        return (
            int((action.x + 0.5) * self.width / self.image.width()),
            int((action.y + 0.5) * self.height / self.image.height()),
        )

    def check(self, newer, action):
        validate(action.history(), "control", self.image.width(), self.image.height())
        if (self.width, self.height, self.focus, self.image.size()) != (
            newer.width,
            newer.height,
            newer.focus,
            newer.image.size(),
        ) or changed(self.image, newer.image, 0.01):
            raise Problem("Screen or focus changed. Request a new step.")
        if action.x is not None:
            area = QRect(action.x - 22, action.y - 22, 45, 45).intersected(self.image.rect())
            if changed(self.image.copy(area), newer.image.copy(area), 0.025):
                raise Problem("The target changed. Request a new step.")


def foreground():
    if sys.platform == "win32":
        from .windows import foreground

        return foreground()
    if QGuiApplication.platformName() == "xcb":
        from Xlib.display import Display

        display = Display()
        try:
            focus = getattr(display.get_input_focus().focus, "id", None)
            if focus is None:
                raise Problem("Focus a window during the countdown.")
            return focus
        finally:
            display.close()
    raise Problem("Control requires Windows or Linux X11.")


MODEL_SIZE = 1440
TEXT_SIZE = 2880


def primary():
    screen = QGuiApplication.primaryScreen()
    if (
        QGuiApplication.platformName() not in ("windows", "xcb")
        or not screen
        or not screen.geometry().topLeft().isNull()
    ):
        raise Problem("Use Windows or X11 with the primary display at (0, 0).")
    return screen


def grab(screen):
    image = screen.grabWindow(0).toImage()
    if image.isNull():
        raise Problem("Could not capture the primary screen.")
    image.setDevicePixelRatio(1)
    return image


def fit(image, size):
    if max(image.width(), image.height()) <= size:
        return image
    return image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def text_image(image, ratio):
    """Scale to logical pixels, where UI text is about the same size at any display scale."""
    if ratio > 1:
        image = image.scaled(
            round(image.width() / ratio),
            round(image.height() / ratio),
            Qt.IgnoreAspectRatio,
            Qt.SmoothTransformation,
        )
    return fit(image, TEXT_SIZE)


def capture(control, ocr=False):
    screen = primary()
    focus = foreground() if control else None
    raw = grab(screen)
    text = text_image(raw, screen.devicePixelRatio()) if ocr else None
    return Frame(fit(raw, MODEL_SIZE), raw.width(), raw.height(), focus, text)


def sample():
    """A small, cheap view of the primary screen for detecting when it stops changing."""
    return thumbnail(grab(primary()))


class Guard:
    """Watch for takeover only during Control. No key values are stored or forwarded."""

    def __init__(self, stop):
        from pynput import keyboard, mouse

        self.cancelled = Event()
        self.panel = QRect()
        self.sending = False

        def cancel():
            self.cancelled.set()
            stop()

        def external(injected):
            # Windows flags synthetic input. X11 may also report it as physical.
            return not self.sending or (sys.platform == "win32" and not injected)

        def key_down(key, injected=False):
            if external(injected):
                cancel()

        def click(x, y, button, pressed, injected=False):
            if pressed and external(injected) and not self.panel.contains(int(x), int(y)):
                cancel()

        def scroll(x, y, dx, dy, injected=False):
            if external(injected):
                cancel()

        self.listeners = [
            keyboard.Listener(on_press=key_down),
            mouse.Listener(on_click=click, on_scroll=scroll),
        ]
        for listener in self.listeners:
            listener.start()

    def close(self):
        self.cancelled.set()
        for listener in self.listeners:
            listener.stop()

    def send(self, frame, action):
        if action.kind not in ("type", "press", "scroll", "click"):
            raise Problem("This step cannot send input.")
        frame.check(capture(True), action)
        if self.cancelled.is_set() or not all(t.is_alive() for t in self.listeners):
            raise Problem("Input monitoring stopped.")
        if frame.focus != foreground():
            raise Problem("Focus changed. Request a new step.")
        self.sending = True
        point = frame.target(action)
        if sys.platform == "win32":
            from .windows import send

            send(action, point)
        else:
            from pynput import keyboard, mouse

            if point is not None:
                pointer = mouse.Controller()
                pointer.position = point
                if action.kind == "click":
                    pointer.click(mouse.Button.left)
                else:
                    pointer.scroll(0, 3 if action.direction == "up" else -3)
            elif action.kind == "type":
                keyboard.Controller().type(action.text)
            else:
                keyboard.Controller().tap(getattr(keyboard.Key, action.key))
