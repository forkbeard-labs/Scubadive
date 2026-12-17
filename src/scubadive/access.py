"""Windows UI Automation: the names and positions of visible controls.

Accessibility data gives exact labels and bounds at any display scale, so built-in
commands try it before text recognition and models receive it as a list of targets.
Every call runs in a background thread with its own COM apartment.
"""

import ctypes
import os
import re
from ctypes import wintypes
from threading import Event, Lock

ROLES = {
    50000: "button",
    50002: "checkbox",
    50003: "combo box",
    50004: "edit",
    50005: "link",
    50007: "list item",
    50011: "menu item",
    50013: "radio button",
    50015: "slider",
    50019: "tab",
    50020: "text",
    50024: "tree item",
    50030: "document",
    50031: "split button",
}
# Controls a person would click or type into. Plain text comes last.
INTERACTIVE = set(ROLES) - {50020}
UNNAMED = {50004, 50030}
NAME, CONTROL_TYPE, RECT, ENABLED, OFFSCREEN, IS_CONTROL = 30005, 30003, 30001, 30010, 30022, 30017
DESCENDANTS = 4
GA_ROOT = 2
LIMIT = 150


def words(text):
    return re.findall(r"\w+", text.casefold())


# comtypes writes its generated wrapper to disk on first use. Two threads must not
# generate it at the same time.
GENERATE = Lock()
WARMED = Event()


def automation():
    """Create the UI Automation client. Generates the comtypes wrapper on first use."""
    import comtypes.client

    with GENERATE:
        module = comtypes.client.GetModule("UIAutomationCore.dll")
    try:
        uia = comtypes.client.CreateObject(module.CUIAutomation8, interface=module.IUIAutomation2)
        # Unresponsive applications must not hold up the next step for long.
        uia.ConnectionTimeout = 1000
        uia.TransactionTimeout = 1500
    except (OSError, AttributeError):
        uia = comtypes.client.CreateObject(module.CUIAutomation, interface=module.IUIAutomation)
    return uia


def root(hwnd):
    user = ctypes.windll.user32
    user.GetAncestor.restype = wintypes.HWND
    return user.GetAncestor(wintypes.HWND(hwnd), GA_ROOT)


def visible(point, roots):
    """True when the point is not covered by an unrelated window."""
    user = ctypes.windll.user32
    user.WindowFromPoint.restype = wintypes.HWND
    hwnd = user.WindowFromPoint(wintypes.POINT(*point))
    return bool(hwnd) and root(hwnd) in roots


def windows(hwnd=None):
    """The foreground window, unless it is ours, and the taskbar."""
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    user.FindWindowW.restype = wintypes.HWND
    found = []
    target = hwnd or user.GetForegroundWindow()
    if target:
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(wintypes.HWND(target), ctypes.byref(pid))
        if hwnd or pid.value != os.getpid():
            found.append(root(target))
    taskbar = user.FindWindowW("Shell_TrayWnd", None)
    if taskbar and taskbar not in found:
        found.append(taskbar)
    return found


def read(uia, hwnd, width, height, roots, origin=(0, 0)):
    cache = uia.CreateCacheRequest()
    for prop in (NAME, CONTROL_TYPE, RECT, ENABLED):
        cache.AddProperty(prop)
    condition = uia.CreateAndCondition(
        uia.CreatePropertyCondition(IS_CONTROL, True),
        uia.CreatePropertyCondition(OFFSCREEN, False),
    )
    found = uia.ElementFromHandle(hwnd).FindAllBuildCache(DESCENDANTS, condition, cache)
    for i in range(min(found.Length, LIMIT * 4)):
        try:
            element = found.GetElement(i)
            kind = element.CachedControlType
            name = " ".join((element.CachedName or "").split())[:80]
            enabled = element.CachedIsEnabled
            rect = element.CachedBoundingRectangle
        except Exception:
            continue  # One provider's failure should not hide the other controls.
        if kind not in ROLES or not enabled or not (name or kind in UNNAMED):
            continue
        if rect.right - rect.left < 4 or rect.bottom - rect.top < 4:
            continue
        center = ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
        if not (0 <= center[0] - origin[0] < width and 0 <= center[1] - origin[1] < height):
            continue
        if not visible(center, roots):
            continue
        yield {"name": name, "role": ROLES[kind], "x": center[0], "y": center[1]}


def collect(width, height, hwnd, origin):
    uia = automation()
    roots = windows(hwnd)
    found = []
    for n, window in enumerate(roots):
        try:
            found.extend(read(uia, window, width, height, set(roots), origin))
        except Exception as e:
            failure(e)
            if n == 0:
                # Without the main window, a name could match the wrong control, such as
                # Search on the taskbar. Fall back to reading the screen instead.
                return []
    found.sort(key=lambda e: e["role"] == "text")
    return found[:LIMIT]


def elements(width, height, hwnd=None, origin=(0, 0)):
    """Visible, enabled controls in physical pixels, interactive ones first. `origin` is
    the desktop's top-left corner, which is negative when a display is left of the primary.

    Best effort: returns an empty list when UI Automation is unavailable or fails.
    """
    import comtypes

    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        owned = True
    except OSError:
        owned = False  # This thread already has an apartment.
    try:
        # COM objects live only inside collect(), so they are released before the
        # apartment closes. A failure keeps no traceback that would hold them.
        try:
            return collect(width, height, hwnd, origin)
        except Exception as e:
            failure(e)
        return []
    finally:
        if owned:
            comtypes.CoUninitialize()


LAST_ERROR = ""


def failure(error):
    """Keep only a short description for diagnostics, never the traceback."""
    global LAST_ERROR
    frame, where = error.__traceback__, ""
    while frame:
        if frame.tb_frame.f_code.co_filename == __file__:
            where = f" in {frame.tb_frame.f_code.co_name} line {frame.tb_lineno}"
        frame = frame.tb_next
    LAST_ERROR = f"{type(error).__name__}{where}: {error}"[:300]


def warm():
    """Generate the comtypes wrapper ahead of the first step, once. Run in a thread."""
    if WARMED.is_set():
        return
    WARMED.set()
    import comtypes

    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        owned = True
    except OSError:
        owned = False
    try:
        try:
            automation()
        except Exception as e:
            failure(e)
    finally:
        if owned:
            comtypes.CoUninitialize()
