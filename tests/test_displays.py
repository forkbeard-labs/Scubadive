"""Several displays with mixed scaling, simulated with Qt's offscreen platform."""

import json
import os
import subprocess
import sys

import pytest

SCRIPT = """
import json
from PySide6.QtCore import QRect
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from scubadive import desktop
from scubadive.actions import Action

app = QApplication([])
found = desktop.layout()
image, rect = desktop.desktop(found)
frame = desktop.Frame(desktop.fit(image, 2880), rect.width(), rect.height(), 1, None,
                      (rect.x(), rect.y()))
left = frame.target(Action("click", "Left", 0, 0))
right = frame.target(Action("click", "Right", frame.image.width() - 1, 10))
panel = desktop.physical(QRect(640, 360, 100, 50))
center = frame.target(Action("scroll", "Read", *frame.center(), direction="down"))
print(json.dumps({
    "names": [screen.name() for screen, _ in found],
    "native": [[r.x(), r.y(), r.width(), r.height()] for _, r in found],
    "desktop": [rect.x(), rect.y(), image.width(), image.height()],
    "left": left,
    "right": right,
    "logical_primary": desktop.logical((960, 540)),
    "logical_side": desktop.logical((-512, 100)),
    "screen_at": desktop.screen_at((-512, 100))[0].name(),
    "panel": [panel.x(), panel.y(), panel.width(), panel.height()],
    "center": center,
}))
"""

CONFIG = {
    "screens": [
        {
            "name": "main",
            "x": 0,
            "y": 0,
            "width": 1280,
            "height": 720,
            "dpr": 1.5,
            "logicalDpi": 96,
            "logicalBaseDpi": 96,
        },
        {
            "name": "side",
            "x": -1024,
            "y": 0,
            "width": 1024,
            "height": 768,
            "dpr": 1,
            "logicalDpi": 96,
            "logicalBaseDpi": 96,
        },
    ]
}


PROBE = """
from PySide6.QtWidgets import QApplication
app = QApplication([])
print(len(app.screens()))
"""


def run(script, config):
    env = {**os.environ, "QT_QPA_PLATFORM": f"offscreen:configfile={config}"}
    return subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=60, env=env
    )


def test_two_displays_with_mixed_scaling(tmp_path):
    config = tmp_path / "screens.json"
    config.write_text(json.dumps(CONFIG))
    probe = run(PROBE, config)
    if probe.returncode or probe.stdout.strip() != "2":
        pytest.skip(f"Qt cannot simulate two displays here (exit {probe.returncode})")
    result = run(SCRIPT, config)
    assert result.returncode == 0, result.stderr[-2000:]
    found = json.loads(result.stdout.strip().splitlines()[-1])
    assert found["names"] == ["main", "side"]
    # The primary display is 1920 x 1080 physical pixels at 150%.
    assert found["native"] == [[0, 0, 1920, 1080], [-1024, 0, 1024, 768]]
    assert found["desktop"] == [-1024, 0, 2944, 1080]
    # Image pixels map back to the physical desktop, including negative coordinates.
    assert found["left"] == [-1024, 0]
    assert 1900 <= found["right"][0] < 1920
    # Scubadive's windows use Qt coordinates on the display that holds the point.
    assert found["logical_primary"] == [640.0, 360.0]
    assert found["logical_side"] == [-512.0, 100.0]
    assert found["screen_at"] == "side"
    assert found["panel"] == [960, 540, 150, 75]
    # Built-in scrolling stays on the main display, not in a gap between displays.
    assert abs(found["center"][0] - 960) <= 2 and abs(found["center"][1] - 540) <= 2
