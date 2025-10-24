#!/usr/bin/env bash
set -euo pipefail

# Interactive installer for AlertBeacon (script placed in scripts/).
# This discovers project root as the parent directory so you can run it from the
# scripts directory and it will operate on the project layout.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV_DIR="$PROJECT_DIR/venv"
SERVICE_FILE="$PROJECT_DIR/systemd/alertbeacon.service"
WRAPPER="$PROJECT_DIR/scripts/run_alertbeacon.sh"

echo "AlertBeacon Linux installer"
echo "Project directory: $PROJECT_DIR"
read -rp "Continue with this directory? [Y/n] " resp
resp=${resp:-Y}
if [[ ! $resp =~ ^[Yy]$ ]]; then
  echo "Aborting. Re-run installer after editing PROJECT_DIR."; exit 1
fi

mkdir -p "$PROJECT_DIR"
cd "$PROJECT_DIR"

has_command() { command -v "$1" >/dev/null 2>&1; }

if has_command python3; then
  echo "python3 found: $(python3 --version)"
else
  echo "python3 not found on PATH. I can try to install it for you."
  if has_command apt-get; then
    PKG_MANAGER="apt"
    INSTALL_CMD="sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip"
  elif has_command dnf; then
    PKG_MANAGER="dnf"
    INSTALL_CMD="sudo dnf install -y python3 python3-venv python3-pip"
  elif has_command yum; then
    PKG_MANAGER="yum"
    INSTALL_CMD="sudo yum install -y python3 python3-venv python3-pip"
  elif has_command pacman; then
    PKG_MANAGER="pacman"
    INSTALL_CMD="sudo pacman -Sy --noconfirm python python-virtualenv"
  else
    PKG_MANAGER="unknown"
  fi

  if [[ $PKG_MANAGER == "unknown" ]]; then
    echo "Could not detect a supported package manager (apt/dnf/yum/pacman)."
    echo "Please install Python 3 manually and re-run this script."; exit 1
  fi

  read -rp "Install python3 using $PKG_MANAGER? This requires sudo. [Y/n] " install_py
  install_py=${install_py:-Y}
  if [[ $install_py =~ ^[Yy]$ ]]; then
    echo "Running: $INSTALL_CMD"
    eval "$INSTALL_CMD"
  else
    echo "Skipping Python install. Aborting."; exit 1
  fi
fi

echo "Creating virtual environment in: $VENV_DIR"
python3 -m venv "$VENV_DIR"
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

if [ -f "$PROJECT_DIR/requirements.txt" ]; then
  echo "Installing requirements..."
  pip install --upgrade pip
  pip install -r "$PROJECT_DIR/requirements.txt"
else
  echo "requirements.txt not found in project root. Skipping pip install."
fi

read -rp "Install and enable systemd service (requires sudo)? [y/N] " svc
svc=${svc:-N}
if [[ $svc =~ ^[Yy]$ ]]; then
  if [ ! -f "$SERVICE_FILE" ]; then
    echo "Service file not found at: $SERVICE_FILE"
    echo "Please copy alertbeacon.service to /etc/systemd/system and edit it manually.";
  else
    echo "Installing systemd unit to /etc/systemd/system/alertbeacon.service"
    sudo cp "$SERVICE_FILE" /etc/systemd/system/alertbeacon.service
    sudo systemctl daemon-reload
    sudo systemctl enable --now alertbeacon.service
    echo "Service enabled and started. Check logs with: sudo journalctl -u alertbeacon -f"
  fi
else
  read -rp "Run the wrapper script now in background (nohup)? [y/N] " runnow
  runnow=${runnow:-N}
  if [[ $runnow =~ ^[Yy]$ ]]; then
    if [ ! -x "$WRAPPER" ]; then
      echo "Making wrapper executable: $WRAPPER"
      chmod +x "$WRAPPER" || true
    fi
    echo "Starting wrapper with nohup..."
    nohup "$WRAPPER" > "$PROJECT_DIR/alertbeacon.out" 2>&1 &
    echo "Started in background. Output: $PROJECT_DIR/alertbeacon.out"
  fi
fi

echo "Installer finished."
