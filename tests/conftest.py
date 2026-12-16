import os

import pytest
from PySide6.QtWidgets import QApplication

from scubadive.app import Assistant
from scubadive.provider import Provider


@pytest.fixture(scope="session")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    panel = Assistant(Provider(""))
    panel.show()
    app.processEvents()
    yield panel
    panel.close()
    app.processEvents()
