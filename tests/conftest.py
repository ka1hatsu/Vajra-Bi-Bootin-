import os

import pytest


@pytest.fixture(scope="session")
def qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    return app


@pytest.fixture
def window(qt_app, monkeypatch, tmp_path):
    from vajra.ui import flash_dialog
    from vajra.ui.main_window import MainWindow

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    devices = [
        dict(path=f"/dev/sd{name}", vendor="Test", model="USB", serial=name, size_bytes=4096)
        for name in ("b", "c")
    ]
    monkeypatch.setattr(flash_dialog, "eligible_usb_devices", lambda: devices)
    window = MainWindow()
    window.show()
    qt_app.processEvents()
    yield window
    window.close()
    window.deleteLater()
    qt_app.processEvents()
