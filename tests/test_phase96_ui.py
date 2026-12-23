from pathlib import Path
from types import SimpleNamespace

from PySide6.QtWidgets import QDialog, QScrollArea

from vajra.ui.download_history_dialog import DownloadHistoryDialog


def test_compact_writer_is_the_start_screen(window):
    assert isinstance(window, QDialog)
    assert window.width() <= 460 and window.height() > window.width()
    assert window.windowTitle() == "Vajra Bi-Bootin"
    assert window.image.isVisible() and window.combo.isVisible()
    assert window.image.isReadOnly()
    assert not window.write.isEnabled()
    assert window.findChild(QScrollArea).horizontalScrollBar().maximum() == 0


def test_classic_icon_scales_from_title_bar_to_launcher(window):
    assert Path("vajra/assets/vajra-classic.png").is_file()
    icon = window.windowIcon()
    assert {16, 24, 32, 48, 256} <= {size.width() for size in icon.availableSizes()}
    for size in (16, 32, 256):
        image = icon.pixmap(size, size).toImage()
        assert image.width() >= size
        assert image.pixelColor(0, 0).alpha() == 0
        assert image.pixelColor(image.width() // 2, image.height() // 2).alpha() > 240


def test_menu_actions(window):
    actions = window.menu.actions()
    menus = {a.text().replace("&", ""): a.menu() for a in actions}
    assert list(menus) == ["File", "Linux", "Tools", "Help"]
    labels = [a.text().rstrip(".") for menu in menus.values() for a in menu.actions()]
    for label in ("Choose Linux", "Scan My PC", "Download ISO", "USB Devices",
                  "Download History", "Operation Reports"):
        assert label in labels


def test_history_reuses_writer_and_digest(window, tmp_path):
    path = tmp_path / "test.iso"
    path.write_bytes(b"image")
    history = DownloadHistoryDialog(window)
    history.flash_requested.connect(window.open_verified_history_image)
    record = SimpleNamespace(path=str(path), expected_sha256="a" * 64)
    history.request_flash(record)
    assert window.image.text() == str(path)
    assert window.verified_sha256 == record.expected_sha256
    window.load_image(str(path))
    assert window.verified_sha256 == ""


def test_catalog_uses_verified_digest(window, tmp_path):
    path = tmp_path / "test.iso"
    path.write_bytes(b"image")
    window.download_flow._ready(str(path), "b" * 64)
    assert window.image.text() == str(path.resolve())
    assert window.verified_sha256 == "b" * 64
