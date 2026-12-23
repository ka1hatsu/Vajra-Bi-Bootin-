from pathlib import Path
from vajra.workflow.session import WorkflowSession, sha256_file

def test_verified_file_detects_change(tmp_path):
    p=tmp_path/"image.iso"; p.write_bytes(b"original")
    x=WorkflowSession(); x.accept_verified_image(p,sha256_file(p),"Test Linux")
    assert x.validate_image_unchanged()
    p.write_bytes(b"changed")
    assert not x.validate_image_unchanged()

def test_flash_has_digest_guard(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from vajra.ui import flash_dialog

    image = tmp_path / "linux.iso"
    image.write_bytes(b"original")
    window.load_image(str(image), sha256_file(image))
    window.confirm.setText("ERASE")
    assert window.write.isEnabled()
    image.write_bytes(b"changed")
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "critical", lambda _, title, msg: errors.append(title))
    monkeypatch.setattr(flash_dialog, "revalidate_target", lambda *args, **kwargs: None)
    window.start()
    assert errors == ["Verified image changed"]
    assert window.worker is None
    assert not window.write.isEnabled()


def test_resolver_digest_signal():
    t=Path("vajra/ui/resolved_download_dialog.py").read_text()
    assert "verified_image_ready=Signal(str,str)" in t
    assert "self.verified_image_ready.emit(path,digest)" in t
