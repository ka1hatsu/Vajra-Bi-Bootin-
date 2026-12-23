import hashlib
import io
from urllib.error import HTTPError

import pytest
from PySide6.QtWidgets import QMessageBox

from vajra.downloader import manager
from vajra.downloads.history import DownloadHistory
from vajra.downloads.session import DownloadSession
from vajra.sources.models import ReleaseImage
from vajra.ui.resolved_download_dialog import ResolvedDownloadDialog


URL = "https://cdimage.ubuntu.com/example.iso"
DIGEST = hashlib.sha256(b"abcdef").hexdigest()


def response(data, length, byte_range=None):
    result = io.BytesIO(data)
    result.status = 206 if byte_range else 200
    result.headers = {"Content-Length": str(length)}
    if byte_range:
        result.headers["Content-Range"] = byte_range
    return result


@pytest.mark.parametrize("data, length", [(b"abc", 6), (b"", 0), (b"abc", 2)])
def test_invalid_length_cannot_replace_existing_file(monkeypatch, tmp_path, data, length):
    dest = tmp_path / "image.iso"
    dest.write_bytes(b"original")
    stream = response(data, length)
    monkeypatch.setattr(manager, "open_download_url", lambda *a, **kw: stream)
    with pytest.raises(manager.DownloadError):
        manager.download_file(URL, dest)
    assert stream.closed
    assert dest.read_bytes() == b"original"


def test_resume_checks_server_offset_before_appending(monkeypatch, tmp_path):
    part = tmp_path / "image.iso.part"
    part.write_bytes(b"abc")
    dest = tmp_path / "image.iso"
    replies = iter([response(b"def", 3, "bytes 2-4/6"), response(b"def", 3, "bytes 3-5/6")])

    def fetch(request, timeout):
        assert request.get_header("Range") == "bytes=3-"
        return next(replies)

    monkeypatch.setattr(manager, "open_download_url", fetch)
    with pytest.raises(manager.DownloadError, match="wrong byte range"):
        manager.download_file(URL, dest, DIGEST)
    assert part.read_bytes() == b"abc" and not dest.exists()
    result = manager.download_file(URL, dest, DIGEST)
    assert result.bytes_written == 6 and dest.read_bytes() == b"abcdef"


def test_cancel_during_hash_then_resume_complete_partial(monkeypatch, tmp_path):
    dest = tmp_path / "image.iso"
    stream = response(b"abcdef", 6)
    monkeypatch.setattr(manager, "open_download_url", lambda *a, **kw: stream)
    with pytest.raises(manager.DownloadCancelled):
        manager.download_file(URL, dest, DIGEST, cancelled=lambda: stream.closed)
    assert not dest.exists()

    def at_end(request, timeout):
        raise HTTPError(URL, 416, "Range not satisfiable", {}, None)

    monkeypatch.setattr(manager, "open_download_url", at_end)
    assert manager.download_file(URL, dest, DIGEST).sha256 == DIGEST
    assert dest.read_bytes() == b"abcdef"


def test_no_checksum_restarts_instead_of_mixing_images(monkeypatch, tmp_path):
    dest = tmp_path / "image.iso"
    (tmp_path / "image.iso.part").write_bytes(b"old")

    def fetch(request, timeout):
        assert not request.has_header("Range")
        return response(b"new", 3)

    monkeypatch.setattr(manager, "open_download_url", fetch)
    manager.download_file(URL, dest)
    assert dest.read_bytes() == b"new"


def test_untrusted_download_leaves_downloading_state(window, monkeypatch, tmp_path):
    monkeypatch.setattr(ResolvedDownloadDialog, "resolve", lambda self: None)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args: None)
    dialog = ResolvedDownloadDialog("test", "amd64", parent=window)
    image = ReleaseImage("Test", "1", "amd64", URL, "example.iso")
    path = str(tmp_path / image.filename)
    dialog.resolved([image])
    dialog.download_session = DownloadSession("test", image, path)
    dialog.download_session.progress(6, 6)
    handed_off = []
    dialog.verified_image_ready.connect(lambda *args: handed_off.append(args))
    dialog.on_complete(path, DIGEST)
    assert dialog.workflow_state == "untrusted"
    assert DownloadHistory().get("test", path).state == "untrusted"
    assert not handed_off


def test_changed_release_cannot_resume_into_old_destination(window, monkeypatch, tmp_path):
    monkeypatch.setattr(ResolvedDownloadDialog, "resolve", lambda self: None)
    original = ReleaseImage("Test", "1", "amd64", URL, "example.iso", DIGEST)
    newer = ReleaseImage("Test", "2", "amd64", URL, "example.iso", "f" * 64)
    path = str(tmp_path / original.filename)
    DownloadSession("test", original, path).cancelled()
    dialog = ResolvedDownloadDialog("test", "amd64", parent=window, resume_destination=path)
    dialog.resolved([newer])
    assert not dialog.download.isEnabled() and dialog.selected_image() is None
    dialog.resolved([newer, original])
    assert dialog.selected_image() == original
