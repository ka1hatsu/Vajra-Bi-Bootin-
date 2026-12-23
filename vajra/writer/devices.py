import json
import platform
import subprocess


class DeviceDetectionError(RuntimeError):
    pass


def _run(command):
    return subprocess.check_output(
        command, stderr=subprocess.STDOUT, text=True
    ).strip()


def _linux_root_parent():
    try:
        source = _run(["findmnt", "-n", "-o", "SOURCE", "/"])
        pkname = _run(["lsblk", "-no", "PKNAME", source])
        return pkname.strip() or source.rsplit("/", 1)[-1]
    except Exception:
        return None


def _device_tree(node):
    yield node
    for child in node.get("children") or []:
        yield from _device_tree(child)


def _linux_devices():
    command = [
        "lsblk", "-J", "-b", "-o",
        "NAME,PATH,MODEL,VENDOR,SERIAL,SIZE,TYPE,RM,RO,TRAN,MOUNTPOINTS"
    ]
    try:
        payload = json.loads(_run(command))
    except Exception as exc:
        raise DeviceDetectionError(f"Could not read block devices: {exc}") from exc

    root_parent = _linux_root_parent()
    devices = []

    for item in payload.get("blockdevices", []):
        if item.get("type") != "disk":
            continue

        name = item.get("name", "")
        transport = (item.get("tran") or "").lower()
        removable_flag = bool(item.get("rm"))
        is_usb = transport == "usb"
        mountpoints = []
        mounted_children = []
        is_system = False
        for node in _device_tree(item):
            mounts = [m for m in node.get("mountpoints") or [] if m]
            mountpoints.extend(mounts)
            if root_parent and node.get("name") == root_parent:
                is_system = True
            if any(m in {"/", "/boot", "/boot/efi", "/usr", "/var", "/home", "[SWAP]"}
                   for m in mounts):
                is_system = True
            if node.get("path") and mounts:
                mounted_children.append({"path": node["path"], "mountpoints": mounts})

        devices.append({
            "name": name,
            "path": item.get("path") or f"/dev/{name}",
            "model": (item.get("model") or "Unknown").strip(),
            "vendor": (item.get("vendor") or "").strip(),
            "serial": (item.get("serial") or "").strip(),
            "size_bytes": int(item.get("size") or 0),
            "transport": transport or "unknown",
            "removable": removable_flag or is_usb,
            "read_only": bool(item.get("ro")),
            "system_disk": is_system,
            "mountpoints": mountpoints,
            "mounted_children": mounted_children,
            "eligible": (removable_flag or is_usb) and not is_system and not bool(item.get("ro")),
        })

    return devices


def list_storage_devices():
    system = platform.system()
    if system == "Linux":
        return _linux_devices()
    raise DeviceDetectionError(
        f"USB device detection supports Linux only. Current platform: {system}."
    )


def eligible_usb_devices():
    return [device for device in list_storage_devices() if device["eligible"]]


def format_size(size_bytes):
    value = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024
