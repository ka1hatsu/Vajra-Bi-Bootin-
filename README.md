# Vajra Bi-Bootin

Vajra writes ISO and IMG files to USB drives. It can also recommend a Linux distribution for your PC and download its ISO.

**USB writing works on Linux only.** You can still browse and download images on Windows.

![Vajra Bi-Bootin with a USB drive and Linux Mint ISO selected](docs/images/classic-dialog.png)

## Install on Linux

Run this once in a terminal as your usual user.

```bash
curl -fsSL https://raw.githubusercontent.com/ka1hatsu/Vajra-Bi-Bootin-/main/install.sh | bash
```

Open **Vajra Bi-Bootin** from your applications menu. Run the same command to update it.

If you already cloned the repo, run `bash install.sh` in its folder.

On Debian and Ubuntu, the installer offers to install missing system packages. On other distributions, install Python 3.10 through 3.14 with `venv`, Qt 6 runtime libraries, `lsblk`, `findmnt`, `pkexec` and `udisksctl` first.

## Make a bootable USB

**Writing erases the selected drive.** Back up anything you want to keep.

1. Plug in the USB drive, click **Refresh** and select it under **Device**.
2. Click **Select** to open an image or use **File → Download ISO**.
3. Leave **Image option** on **Auto** to keep the image’s layout.
4. Type `ERASE` and click **Start**. Check the drive’s path, model and size before confirming.

If you’re unsure which distribution to use, try **Linux → Scan My PC**.
