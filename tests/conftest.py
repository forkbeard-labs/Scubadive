import os

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from scubadive.app import Assistant
from scubadive.provider import Provider


@pytest.fixture(scope="session")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    settings = QSettings(str(tmp_path / "test.ini"), QSettings.IniFormat)
    panel = Assistant(Provider(""), settings)
    panel.show()
    app.processEvents()
    yield panel
    panel.close()
    app.processEvents()
