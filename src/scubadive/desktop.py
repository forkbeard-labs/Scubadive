"""Primary screen capture, approval checks, and the live input boundary."""

import math
import sys
from dataclasses import dataclass
from threading import Event, Thread

from PySide6.QtCore import QBuffer, QIODevice, QPoint, QRect, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter

from .actions import SENDABLE, Problem, Stale, validate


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
    # The physical desktop position of the image's top-left corner. Displays left of or
    # above the primary display have negative coordinates.
    origin: tuple = (0, 0)

    def jpeg(self):
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        # Quality 75 is about a third smaller than 90 with no visible loss on UI text.
        if not self.image.save(buf, "JPEG", 75):
            raise Problem("Could not encode the screen.")
        return bytes(buf.data())

    def thumbnail_jpeg(self, size=720, quality=60):
        """A small copy for context, such as the screen before the last step."""
        small = fit(self.image, size)
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if not small.save(buf, "JPEG", quality):
            raise Problem("Could not encode the screen.")
        return bytes(buf.data())

    def point(self, x, y):
        """Image pixel to physical desktop pixel."""
        return (
            self.origin[0] + int((x + 0.5) * self.width / self.image.width()),
            self.origin[1] + int((y + 0.5) * self.height / self.image.height()),
        )

    def target(self, action):
        if action.x is None:
            return None
        return self.point(action.x, action.y)

    def center(self):
        """The primary display's center in image pixels."""
        rect = native(QGuiApplication.primaryScreen())
        x = (rect.center().x() - self.origin[0]) * self.image.width() // self.width
        y = (rect.center().y() - self.origin[1]) * self.image.height() // self.height
        return (
            max(0, min(self.image.width() - 1, x)),
            max(0, min(self.image.height() - 1, y)),
        )

    def targets(self, action):
        return tuple(self.point(x, y) for x, y in action.points)

    def check(self, newer, action):
        validate(action.history(), "control", self.image.width(), self.image.height())
        if (self.width, self.height, self.origin, self.focus, self.image.size()) != (
            newer.width,
            newer.height,
            newer.origin,
            newer.focus,
            newer.image.size(),
        ) or changed(self.image, newer.image, 0.01):
            raise Stale("Screen or focus changed. Request a new step.")
        for x, y in action.points:
            area = QRect(x - 22, y - 22, 45, 45).intersected(self.image.rect())
            if changed(self.image.copy(area), newer.image.copy(area), 0.025):
                raise Stale("The target changed. Request a new step.")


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


def native(screen):
    """A display's rectangle in physical desktop pixels. Qt keeps each display's top-left
    corner at its native position and scales only the size."""
    g = screen.geometry()
    ratio = screen.devicePixelRatio()
    return QRect(g.x(), g.y(), round(g.width() * ratio), round(g.height() * ratio))


def layout():
    """Every display, primary first, with its physical rectangle."""
    first = QGuiApplication.primaryScreen()
    ordered = [first] + [s for s in QGuiApplication.screens() if s is not first]
    return [(screen, native(screen)) for screen in ordered if screen]


def displays():
    if QGuiApplication.platformName() not in ("windows", "xcb") or not layout():
        raise Problem("Control requires Windows or Linux X11.")
    return layout()


def screen_at(point):
    """The display holding a physical point, or the primary display."""
    found = layout()
    for screen, rect in found:
        if rect.contains(QPoint(*point)):
            return screen, rect
    return found[0]


def logical(point):
    """Physical desktop pixel to Qt coordinates, for placing Scubadive's own windows."""
    screen, rect = screen_at(point)
    ratio = screen.devicePixelRatio()
    return (rect.x() + (point[0] - rect.x()) / ratio, rect.y() + (point[1] - rect.y()) / ratio)


def physical(rect):
    """A Qt rectangle on one display to physical desktop pixels."""
    screen = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
    g = screen.geometry()
    ratio = screen.devicePixelRatio()
    return QRect(
        round(g.x() + (rect.x() - g.x()) * ratio),
        round(g.y() + (rect.y() - g.y()) * ratio),
        round(rect.width() * ratio),
        round(rect.height() * ratio),
    )


def grab(screen):
    image = screen.grabWindow(0).toImage()
    if image.isNull():
        raise Problem("Could not capture the screen.")
    image.setDevicePixelRatio(1)
    return image


def desktop(found=None):
    """All displays in one image of the physical desktop, with its rectangle."""
    found = found or displays()
    if len(found) == 1:
        screen, rect = found[0]
        image = grab(screen)
        return image, QRect(rect.topLeft(), image.size())
    union = QRect()
    for _, rect in found:
        union = union.united(rect)
    canvas = QImage(union.size(), QImage.Format_RGB32)
    canvas.fill(0)
    painter = QPainter(canvas)
    for screen, rect in found:
        image = grab(screen)
        if image.size() != rect.size():
            image = image.scaled(rect.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        painter.drawImage(rect.topLeft() - union.topLeft(), image)
    painter.end()
    return canvas, union


def fit(image, size):
    if max(image.width(), image.height()) <= size:
        return image
    return image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def text_image(image, ratio, size=TEXT_SIZE):
    """Scale to logical pixels, where UI text is about the same size at any display scale."""
    if ratio > 1:
        image = image.scaled(
            round(image.width() / ratio),
            round(image.height() / ratio),
            Qt.IgnoreAspectRatio,
            Qt.SmoothTransformation,
        )
    return fit(image, size)


def capture(control, ocr=False):
    found = displays()
    focus = foreground() if control else None
    raw, rect = desktop(found)
    # Side-by-side displays get more pixels so text stays readable.
    room = min(len(found), 2)
    text = None
    if ocr:
        # With mixed scaling, keep the sharper display's text at least logical size.
        ratio = min(screen.devicePixelRatio() for screen, _ in found)
        text = text_image(raw, ratio, TEXT_SIZE * room)
    image = fit(raw, MODEL_SIZE * room)
    return Frame(image, rect.width(), rect.height(), focus, text, (rect.x(), rect.y()))


def sample():
    """A small, cheap view of every display for detecting when the screen stops changing."""
    return thumbnail(desktop()[0])


def warm():
    """Prepare Windows UI Automation in the background so the first step is not slow."""
    if sys.platform == "win32":
        from .access import warm

        Thread(target=warm, daemon=True).start()


def elements(frame, timeout=2.5):
    """Visible named controls in image coordinates, from Windows UI Automation.

    Empty off Windows, on failure, or when an unresponsive application keeps the
    accessibility tree from answering within the timeout.
    """
    if sys.platform != "win32":
        return []
    from .access import elements as read

    result = []
    worker = Thread(
        target=lambda: result.extend(read(frame.width, frame.height, origin=frame.origin)),
        daemon=True,
    )
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        return []
    sx = frame.image.width() / frame.width
    sy = frame.image.height() / frame.height
    found = []
    for element in list(result):
        x = min(frame.image.width() - 1, int((element["x"] - frame.origin[0]) * sx))
        y = min(frame.image.height() - 1, int((element["y"] - frame.origin[1]) * sy))
        found.append({**element, "x": x, "y": y})
    return found


class Guard:
    """Watch for takeover only during Control. No key values are stored or forwarded.

    `stop(guard, reason)` receives "esc" for the Escape key and "input" for any other physical key,
    click, scroll or a deliberate mouse movement. After the first stop only Escape is
    reported, so a second press can end the session.
    """

    MOVE = 30  # Physical pixels of pointer travel that count as taking over.

    def __init__(self, stop):
        from pynput import keyboard, mouse

        self.cancelled = Event()
        self.panel = QRect()
        self.sending = False
        self.anchor = None

        def trigger(reason):
            if self.cancelled.is_set() and reason != "esc":
                return
            self.cancelled.set()
            stop(self, reason)

        def external(injected):
            # Windows flags synthetic input. X11 may also report it as physical.
            return not self.sending or (sys.platform == "win32" and not injected)

        def key_down(key, injected=False):
            if external(injected):
                trigger("esc" if key == keyboard.Key.esc else "input")

        def click(x, y, button, pressed, injected=False):
            if pressed and external(injected) and not self.panel.contains(int(x), int(y)):
                trigger("input")

        def scroll(x, y, dx, dy, injected=False):
            if external(injected):
                trigger("input")

        def move(x, y, injected=False):
            # Cursor placement for our own input may not be flagged as injected.
            if self.sending or injected or self.panel.contains(int(x), int(y)):
                self.anchor = None
                return
            if self.anchor is None:
                self.anchor = (x, y)
            elif abs(x - self.anchor[0]) + abs(y - self.anchor[1]) > self.MOVE:
                trigger("input")

        self.listeners = [
            keyboard.Listener(on_press=key_down),
            mouse.Listener(on_click=click, on_scroll=scroll, on_move=move),
        ]
        for listener in self.listeners:
            listener.start()

    def close(self):
        self.cancelled.set()
        for listener in self.listeners:
            listener.stop()

    def send(self, frame, action, first=True):
        """Check, then send one input. Later steps in a sequence skip the screen check
        because the first step is expected to change the screen."""
        if action.kind not in SENDABLE:
            raise Problem("This step cannot send input.")
        if first:
            frame.check(capture(True), action)
        if self.cancelled.is_set() or not all(t.is_alive() for t in self.listeners):
            raise Problem("Input monitoring stopped.")
        focus = foreground()
        if first and frame.focus != focus:
            raise Stale("Focus changed. Request a new step.")
        self.sending = True
        self.anchor = None
        points = frame.targets(action)
        if sys.platform == "win32":
            from .windows import send

            send(action, points)
        else:
            x11_send(action, points)


class Watch:
    """In Guide, notice when the person clicks near the marker. Clicks only, no keys."""

    def __init__(self, point, radius, clicked):
        from pynput import mouse

        def click(x, y, button, pressed, injected=False):
            if pressed and not injected and math.dist((x, y), point) <= radius:
                clicked()
                return False

        self.listener = mouse.Listener(on_click=click)
        self.listener.start()

    def close(self):
        self.listener.stop()


def pointer():
    """The pointer's position in physical desktop pixels."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        point = wintypes.POINT()
        if not ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
            raise Problem("Could not read the pointer position.")
        return point.x, point.y
    from pynput import mouse

    x, y = mouse.Controller().position
    return int(x), int(y)


def place(point):
    """Put the pointer back where the person left it."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.SetCursorPos(*point)
        return
    from pynput import mouse

    mouse.Controller().position = point


PYNPUT_KEYS = {"esc": "esc", "pageup": "page_up", "pagedown": "page_down", "win": "cmd"}


def pynput_key(name):
    from pynput import keyboard

    if len(name) == 1:
        return name
    if name in ("plus", "minus"):
        return "+" if name == "plus" else "-"
    return getattr(keyboard.Key, PYNPUT_KEYS.get(name, name))


def x11_send(action, points):
    import time

    from pynput import keyboard, mouse

    pointer = mouse.Controller()
    keys = keyboard.Controller()
    if points:
        pointer.position = points[0]
    match action.kind:
        case "click":
            pointer.click(mouse.Button.left)
        case "double_click":
            pointer.click(mouse.Button.left, 2)
        case "right_click":
            pointer.click(mouse.Button.right)
        case "scroll":
            pointer.scroll(0, 3 if action.direction == "up" else -3)
        case "drag":
            (x1, y1), (x2, y2) = points
            pointer.press(mouse.Button.left)
            for i in range(1, 13):
                pointer.position = (x1 + (x2 - x1) * i // 12, y1 + (y2 - y1) * i // 12)
                time.sleep(0.015)
            pointer.release(mouse.Button.left)
        case "type":
            keys.type(action.text)
        case "press":
            keys.tap(pynput_key(action.key))
        case "hotkey":
            *mods, key = action.keys.split("+")
            with keys.pressed(*(pynput_key(m) for m in mods)):
                keys.tap(pynput_key(key))
