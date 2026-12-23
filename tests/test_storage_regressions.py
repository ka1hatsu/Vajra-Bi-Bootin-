import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from vajra.boot import prepared_helper, preflight_media, process_runner
from vajra.boot.iso_inspector import IsoInspectionError
from vajra.writer import devices, helper_client
from vajra.writer.preflight import PreflightError, ensure_image_fits


@pytest.mark.parametrize("mount", ["/", "/boot/efi", "[SWAP]"])
def test_nested_system_mount_blocks_usb(monkeypatch, mount):
    volume = dict(name="dm-0", path="/dev/dm-0", mountpoints=[mount])
    partition = dict(name="sdb1", children=[volume])
    disk = dict(name="sdb", type="disk", tran="usb", children=[partition])
    payload = json.dumps({"blockdevices": [disk]})
    monkeypatch.setattr(devices, "_run", lambda cmd: payload)
    monkeypatch.setattr(devices, "_linux_root_parent", lambda: None)
    result, = devices._linux_devices()
    assert result["system_disk"] and not result["eligible"]
    assert mount in result["mountpoints"]


def test_whole_disk_mount_included_for_unmount(monkeypatch):
    disk = dict(name="sdb", type="disk", path="/dev/sdb", tran="usb", mountpoints=["/media/test"])
    monkeypatch.setattr(devices, "_run", lambda cmd: json.dumps({"blockdevices": [disk]}))
    monkeypatch.setattr(devices, "_linux_root_parent", lambda: "sda")
    result, = devices._linux_devices()
    assert result["eligible"]
    assert result["mounted_children"] == [{"path": "/dev/sdb", "mountpoints": ["/media/test"]}]


def test_empty_or_same_drive_source_is_rejected(tmp_path):
    image = tmp_path / "test.iso"
    image.touch()
    device = dict(size_bytes=1000)
    with pytest.raises(PreflightError, match="empty"):
        ensure_image_fits(image, device)
    image.write_bytes(b"data")
    device["mountpoints"] = [tmp_path.as_posix()]
    with pytest.raises(PreflightError, match="another drive"):
        ensure_image_fits(image, device)


def test_failed_helper_launch_reports_once(qt_app, monkeypatch, tmp_path):
    missing = str(tmp_path / "missing_program")
    monkeypatch.setattr(helper_client, "build_privileged_command", lambda *args: [missing])
    client = helper_client.HelperClient("", "", None)
    errors = []
    client.failed.connect(errors.append)
    client.start()
    client.process.waitForStarted(1500)
    qt_app.processEvents()
    assert client.terminal_event and len(errors) == 1 and errors[0]
    client.finished(1, None)
    assert len(errors) == 1


def test_malformed_progress_does_not_break_terminal_event(qt_app, monkeypatch):
    monkeypatch.setattr(helper_client, "build_privileged_command", lambda *args: ["unused"])
    client = helper_client.HelperClient("", "", None)
    seen = []
    client.progress.connect(seen.append)
    for message in ('[]', '{"event":"progress","value":"bad"}', '{"event":"progress","value":45}',
                    '{"event":"complete"}', '{"event":"progress","value":13}'):
        client._handle_line(message)
    assert client.terminal_event and seen == [45]


def test_cancel_before_launch_skips_command(monkeypatch):
    monkeypatch.setattr(process_runner.subprocess, "Popen", lambda *a, **kw: pytest.fail("launched"))
    with pytest.raises(process_runner.ManagedCommandError, match="cancelled"):
        process_runner.run_managed(["unused"], cancel_check=lambda: True)


def test_unmount_failure_never_removes_media_contents(tmp_path, monkeypatch):
    mount = tmp_path / "mount"
    mount.mkdir()
    monkeypatch.setattr(prepared_helper.tempfile, "mkdtemp", lambda **kwargs: str(mount))
    monkeypatch.setattr(prepared_helper, "run", lambda *a, **kw: None)
    monkeypatch.setattr(prepared_helper.subprocess, "run",
                        lambda *a, **kw: SimpleNamespace(returncode=1, stderr="busy"))
    with pytest.raises(prepared_helper.PreparedMediaError, match="busy"):
        with prepared_helper.mounted_partition("dummy", None) as directory:
            (Path(directory) / "keep").write_text("preserve")
    assert (mount / "keep").read_text() == "preserve"


def test_iso_inspection_error_is_handled_before_preparation(monkeypatch):
    def fail(_):
        raise IsoInspectionError("invalid image")

    monkeypatch.setattr(preflight_media, "check_backend_available", lambda plan: None)
    monkeypatch.setattr(preflight_media, "inspect_iso", fail)
    with pytest.raises(preflight_media.MediaPreflightError, match="invalid image"):
        preflight_media.run_media_preflight("test.iso", 1000, None)
