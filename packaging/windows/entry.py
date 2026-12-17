"""Entry point for the desktop distribution."""

import sys

from scubadive.app import main


def check_install():
    """Exercise the frozen runtime without sending input or capturing the desktop."""
    from pynput import keyboard, mouse
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication

    from scubadive.actions import find_label
    from scubadive.audio import Recorder
    from scubadive.ui import logo

    app = QApplication([])
    if not all((Recorder, keyboard.Controller, mouse.Controller, app.primaryScreen())):
        return 1
    if logo().toImage().pixelColor(40, 40).alpha() == 0:
        return 2
    from pathlib import Path

    image = QImage(str(Path(sys._MEIPASS) / "ocean.png")).convertToFormat(QImage.Format_RGB32)
    if image.isNull() or not find_label(image, "Ocean"):
        return 3
    # Live mode loads these on demand, so check that they were bundled.
    from websockets.sync.client import connect

    from scubadive import liveaudio, realtime

    if not (connect and liveaudio.Mic and realtime.Live):
        return 6
    if sys.platform == "win32":
        # UI Automation generates its comtypes wrapper on first use, outside the bundle.
        from scubadive.access import automation

        if automation().GetRootElement() is None:
            return 5
    return 0


if __name__ == "__main__":
    if "--check-install" in sys.argv:
        try:
            status = check_install()
        except Exception:
            import traceback
            from pathlib import Path
            from tempfile import gettempdir

            Path(gettempdir(), "Scubadive-check.log").write_text(
                traceback.format_exc(), encoding="utf-8"
            )
            status = 4
        sys.exit(status)
    sys.exit(main())
