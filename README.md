# Vajra Bi-Bootin

Vajra writes ISO and IMG files to USB drives. It can also recommend a Linux distribution for your PC and download its ISO.

**USB writing works on Linux only.** You can still browse and download images on Windows.

![Vajra Bi-Bootin with a USB drive and Linux Mint ISO selected](docs/images/classic-dialog.png)

## Run on Linux

Use Python 3.10–3.12. USB writing needs `lsblk`, `findmnt` and `pkexec`. Vajra uses `udisksctl` to unmount drives.

```bash
git clone https://github.com/ka1hatsu/Vajra-Bi-Bootin-.git
cd Vajra-Bi-Bootin-
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

## Make a bootable USB

**Writing erases the selected drive.** Back up anything you want to keep.

1. Plug in the USB drive, click **Refresh** and select it under **Device**.
2. Click **Select** to open an image or use **File → Download ISO**.
3. Leave **Image option** on **Auto** to keep the image’s layout.
4. Type `ERASE` and click **Start**. Check the drive’s path, model and size before confirming.

If you’re unsure which distribution to use, try **Linux → Scan My PC**.
