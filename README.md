# AlertBeacon

Lightweight monitor poller that queries Elastic/Kibana-style endpoints and sends notifications (email by default).

Project layout (organized)
- `main.py` - the application entry point.
- `requirements.txt` - Python dependencies (PyYAML, aiohttp).
- `config/` - configuration files (see `config/config.yml` sample).
- `scripts/` - helper scripts and installers:
	- `scripts/run_alertbeacon.sh` - Linux wrapper (discovers project root and venv).
	- `scripts/run_alertbeacon.bat` - Windows wrapper (discovers project root and venv).
	- `scripts/install_linux.sh` - interactive Linux installer (creates venv, installs deps, installs systemd service).
	- `scripts/install_windows_task.ps1` - interactive Windows installer (creates venv, installs deps, registers Scheduled Task).
- `systemd/` - contains `systemd/alertbeacon.service` example unit file (use when installing to /opt/alertbeacon)
- `README.md` - this documentation.

Overview
--------
This project polls configured Elastic endpoints and notifies recipients when alerts are found. It is designed to run continuously and can be installed as a service on Linux (systemd) or as a Scheduled Task on Windows.

Quick setup (Linux)
-------------------
1. Copy the project to a folder, e.g. `/opt/alertbeacon`.
2. Create a Python virtual environment and install dependencies:

```bash
python3 -m venv /opt/alertbeacon/venv
/opt/alertbeacon/venv/bin/pip install -r /opt/alertbeacon/requirements.txt
```

3. The wrapper script now lives in `scripts/run_alertbeacon.sh` and will auto-discover the project root and virtualenv
	(no manual PROJECT_DIR edits required). If you installed to `/opt/alertbeacon` you can run the wrapper directly:

```bash
/opt/alertbeacon/scripts/run_alertbeacon.sh
```

4. Copy the example systemd unit from `systemd/alertbeacon.service` to `/etc/systemd/system/alertbeacon.service` and edit
	`WorkingDirectory` and `ExecStart` to match your installation (for example `/opt/alertbeacon`):

```bash
sudo cp alertbeacon.service /etc/systemd/system/alertbeacon.service
sudo systemctl daemon-reload
sudo systemctl enable --now alertbeacon.service
sudo journalctl -u alertbeacon -f
```

Quick setup (Windows)
---------------------
Option A — Scheduled Task (no external tools required)
1. Place the project in a folder, e.g. `C:\Services\AlertBeacon`.
2. Edit `run_alertbeacon.bat` and set `VENV_DIR` if you use a virtualenv.
3. Open an elevated PowerShell (Run as Administrator) and run:

```powershell
Set-Location C:\Services\AlertBeacon

# Run the installer script from the project root (scripts lives in the project):
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_windows_task.ps1
```

This registers a Scheduled Task that runs the batch wrapper at system startup.

Option B — NSSM (recommended if you want a true Windows Service)
- Download NSSM (https://nssm.cc) and use it to install a service pointing to `run_alertbeacon.bat` or `python.exe` with `main.py` as argument. NSSM handles automatic restarts and logs.

Notes
-----
- `smtplib` and `email` are part of the Python standard library and don't need to be listed in `requirements.txt`.
- Update `config.yml` (or `alertbeacon.yml` if you prefer) with the servers, credentials, and notification settings before starting.
- For systemd, logs are available via `journalctl -u alertbeacon`.
- For the Windows scheduled task, configure the scheduled task principal and run level to match your security requirements.

Installers (interactive)
------------------------
Two interactive installer helpers are included to simplify first-time setup on Linux and Windows. Both
scripts will check for Python 3, optionally install it (where supported), create a virtual environment,
install the dependencies from `requirements.txt`, and then either install the service or run the wrapper.

- `install_linux.sh` — An interactive Bash installer that:
	- Detects `python3` and common package managers (apt, dnf, yum, pacman). If Python is missing it can attempt
		to install it via the detected package manager (uses `sudo`).
	- Creates a venv in the project directory and installs `requirements.txt` into it.
	- Offers to install the `alertbeacon.service` systemd unit (copies the provided unit to `/etc/systemd/system/`),
		enable & start it, or to run the wrapper script in the background with `nohup`.

- `install_windows_task.ps1` — A PowerShell installer that:
	- Re-launches itself elevated if not already running as Administrator.
	- Checks for Python on PATH and will attempt to install it via `winget` if available; otherwise it will open the
		Python download page and prompt for manual install.
	- Creates a virtualenv (default `venv` in the project folder), installs `requirements.txt` into it, and
		registers a Scheduled Task that runs `run_alertbeacon.bat` at system startup.
	- Optionally starts the wrapper script interactively after installation.

Security & elevation notes
--------------------------
- Both installers require elevated privileges for package installs and for creating system services/tasks. The
	Windows installer will prompt for elevation and re-launch itself as Administrator when needed. The Linux
	installer uses `sudo` for package manager and systemd operations.

Troubleshooting
---------------
- If the service fails to start on Linux: check `sudo journalctl -xe` and `sudo journalctl -u alertbeacon` for errors. Verify the `ExecStart` path and that the user has permissions to run the script and access the project directory.
- If the Python process exits immediately, try running `run_alertbeacon.sh` (or `run_alertbeacon.bat`) manually to see console errors.
- On Windows, run `Task Scheduler` and check the `History` and last run result for the task. You can also run the batch file manually to see errors.

Next steps / improvements
------------------------
- Add a proper Windows Service wrapper (pywin32 or use NSSM) for better service semantics.
- Add logging to file rotating logs instead of relying only on stdout/syslog.
- Add configurable supervision (restart limits, backoff strategies).

If you'd like, I can adapt the Linux unit to deploy the files automatically, or create an installer PowerShell script that copies files and registers the scheduled task for you. Tell me which platform (Linux distribution and target Windows version) you want me to test or automate and I will proceed.
