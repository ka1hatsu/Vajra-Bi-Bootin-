#!/usr/bin/env bash
# Run with bash install.sh from a checkout, or pipe the published script to bash.
set -euo pipefail
script_path=${BASH_SOURCE[0]:-}

fail() {
    printf 'Vajra: %s\n' "$*" >&2
    exit 1
}

system_packages() {
    # Only offer system changes from an interactive desktop terminal.
    # All application files and Python packages belong to the current user.
    if ! command -v apt-get >/dev/null || ! command -v sudo >/dev/null || [[ ! -t 2 ]]; then
        return
    fi
    local packages=() package
    for package in python3 python3-venv libegl1 libgl1 libxkbcommon-x11-0 \
        libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xkb1 \
        util-linux udisks2 pkexec; do
        if [[ $(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null) != installed ]]; then
            packages+=("$package")
        fi
    done
    if (( ${#packages[@]} )); then
        printf 'Missing system packages: %s\n' "${packages[*]}"
        local answer
        read -r -p "Install these with apt? [Y/n] " answer </dev/tty
        case "$answer" in
            ""|y|Y|yes|Yes) sudo apt-get install -y "${packages[@]}" </dev/tty ;;
        esac
    fi
}

install_vajra() {
    [[ $(uname -s) == Linux ]] || fail "This installer requires Linux."
    (( EUID != 0 )) || fail "Run this as your desktop user without sudo."
    local data="${XDG_DATA_HOME:-$HOME/.local/share}"
    [[ $data == /* ]] || fail "XDG_DATA_HOME must be an absolute path."
    local root="$data/vajra-bi-bootin" menu="$data/applications" source
    if [[ -e $root/app && ! -f $root/app/.vajra-installed ]]; then
        fail "There is an existing unrecognized folder at $root/app. Please move it first."
    fi
    mkdir -p "$root" "$menu"
    stage=$(mktemp -d "$root/.install.XXXXXXXX")
    trap 'rm -rf -- "$stage"' EXIT

    if [[ -n $script_path ]]; then
        source=$(cd "$(dirname "$script_path")" && pwd)
    else
        source="$stage/source"
        mkdir "$source"
        curl -fsSL https://codeload.github.com/ka1hatsu/Vajra-Bi-Bootin-/tar.gz/refs/heads/main |
            tar -xz --strip-components=1 -C "$source"
    fi
    [[ -f $source/vajra/assets/vajra-classic.png && -f $source/requirements.txt ]] ||
        fail "Run bash install.sh from a complete Vajra checkout."

    system_packages
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' ||
        fail "Install Python 3.10 or later with venv support."
    local py="$root/venv/bin/python"
    python3 -m venv "$root/venv" || fail "Install the Python venv package and retry."
    echo "Installing Vajra and its Python packages..."
    "$py" -m pip install --disable-pip-version-check --timeout 60 -q -r "$source/requirements.txt"

    mkdir "$stage/app"
    cp -R "$source/main.py" "$source/vajra" "$stage/app/"
    (cd "$stage/app" && "$py" -c 'from vajra.ui.main_window import MainWindow')
    touch "$stage/app/.vajra-installed"
    if [[ -d $root/app ]]; then
        mv "$root/app" "$stage/previous"
    fi
    if ! mv "$stage/app" "$root/app"; then
        if [[ -d $stage/previous ]]; then mv "$stage/previous" "$root/app"; fi
        fail "Could not install the application files."
    fi

    # Quote paths according to the desktop entry format, without a shell at launch.
    "$py" - "$root" "$menu" <<'PY'
import sys
from pathlib import Path

root, menu = map(Path, sys.argv[1:])

def argument(path):
    value = str(path).replace("%", "%%")
    for char in ('\\', '"', '`', '$'):
        value = value.replace(char, "\\" + char)
    return '"' + value.replace("\\", "\\\\") + '"'

launcher = menu / "vajra-bi-bootin.desktop"
entry = f"""[Desktop Entry]
Type=Application
Name=Vajra Bi-Bootin
Comment=Create a bootable USB drive
Exec={argument(root / 'venv/bin/python')} {argument(root / 'app/main.py')}
Icon={root / 'app/vajra/assets/vajra-classic.png'}
Terminal=false
Categories=Utility;
Keywords=USB;ISO;Linux;Boot;
"""
launcher.write_text(entry, encoding="utf-8")
PY
    if command -v update-desktop-database >/dev/null; then
        update-desktop-database "$menu" || true
    fi
    echo "Installed. Open Vajra Bi-Bootin from your applications menu."
    local tool
    for tool in lsblk findmnt pkexec udisksctl; do
        command -v "$tool" >/dev/null || echo "Missing USB tool: $tool"
    done
}

install_vajra
