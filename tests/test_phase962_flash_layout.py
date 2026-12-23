from pathlib import Path

from PySide6.QtWidgets import QLabel

from vajra.ui import flash_dialog


def test_layout_sections(window):
    assert [label.text() for label in window.findChildren(QLabel, "sectionLabel")] == [
        "Drive Properties", "Format Options", "Status",
    ]
    assert window.confirm.objectName() == "eraseConfirmation"


def test_workflow_preserved():
    ui = Path("vajra/ui/flash_dialog.py").read_text()
    for name in ("ensure_image_fits", "revalidate_target", "HelperClient",
                 "FlashOperationLog", "assess_interruption", "run_media_preflight"):
        assert name in ui
    assert "verify_written_image(" in Path("vajra/writer/helper.py").read_text()


def test_selection_changes_reset_confirmation(window, tmp_path):
    image = tmp_path / "linux.iso"
    image.write_bytes(b"iso")
    window.load_image(str(image))
    window.confirm.setText("erase")
    assert not window.write.isEnabled()
    window.confirm.setText("ERASE")
    assert window.write.isEnabled()
    window.combo.setCurrentIndex(1)
    assert not window.write.isEnabled() and not window.confirm.text()
    window.confirm.setText("ERASE")
    window.refresh()
    assert not window.write.isEnabled() and not window.confirm.text()


def test_layout_options_follow_mode(window, tmp_path):
    image = tmp_path / "linux.iso"
    image.write_bytes(b"iso")
    window.load_image(str(image))
    assert not window.partition_scheme.isEnabled()
    window.image_option.setCurrentText("Extract ISO to prepared USB")
    assert window.partition_scheme.isEnabled()
    window.partition_scheme.setCurrentText("GPT")
    window.target_system.setCurrentText("BIOS / Legacy")
    window.confirm.setText("ERASE")
    assert not window.write.isEnabled()
    window.image_option.setCurrentText("Raw image write")
    assert window.partition_scheme.currentText() == "Auto"
    assert not window.volume_label.isEnabled()
    assert not window.confirm.text()


def test_block_oversize_and_missing_target(window, tmp_path, monkeypatch):
    image = tmp_path / "linux.iso"
    image.write_bytes(bytes(4097))
    window.load_image(str(image))
    window.confirm.setText("ERASE")
    assert not window.write.isEnabled()
    monkeypatch.setattr(flash_dialog, "eligible_usb_devices", lambda: [])
    window.refresh()
    image.write_bytes(b"iso")
    window.load_image(str(image))
    window.confirm.setText("ERASE")
    assert not window.write.isEnabled()


def test_busy_window_cannot_close_or_change_selection(window):
    window.set_busy(True)
    assert not window.settings.isEnabled()
    assert not window.menu.isEnabled()
    assert window.cancel.isVisible()
    window.reject()
    assert not window.close() and window.isVisible()
    window.set_busy(False)
    assert not window.cancel.isVisible()
    assert window.close()
