<#
Install a Scheduled Task that runs AlertBeacon at system startup.
Place this script in the `scripts/` directory and run it from there (it will
discover the project root as the parent directory).
Run this PowerShell script as Administrator. Edit the $ScriptPath and $TaskName variables as needed.
#>

param(
    [string]$TaskName = "AlertBeacon",
    [string]$ScriptPath = "$PSScriptRoot\run_alertbeacon.bat",
    [string]$User = "$env:COMPUTERNAME\$env:USERNAME",
    [string]$VenvDir = "$PSScriptRoot\..\venv"
)

function Test-IsAdmin {
    $current = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($current)
    return $principal.IsInRole([Security.Principal.WindowsBuiltinRole]::Administrator)
}

if (-not (Test-IsAdmin)) {
    Write-Warning "This script should be run as Administrator. Re-launching as admin..."
    Start-Process -FilePath powershell -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`"" -Verb RunAs
    exit
}

if (-not (Test-Path $ScriptPath)) {
    Write-Error "Script path not found: $ScriptPath"
    exit 1
}

Write-Host "Preparing to install/register AlertBeacon Scheduled Task: $TaskName"

# Check for python
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
$pyLauncher = Get-Command py -ErrorAction SilentlyContinue
if ($pythonCmd -or $pyLauncher) {
    Write-Host "Python found: " -NoNewline
    if ($pythonCmd) { $pythonCmd.Source; } else { $pyLauncher.Source }
} else {
    Write-Warning "Python not found on PATH."
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        $doInstall = Read-Host "Winget is available. Install Python 3 now? [Y/n]"
        $doInstall = $doInstall.Trim(); if ($doInstall -eq '') { $doInstall = 'Y' }
        if ($doInstall -match '^[Yy]') {
            Write-Host "Installing Python via winget (may prompt)..."
            try {
                winget install --id Python.Python.3 -e --accept-package-agreements --accept-source-agreements
            } catch {
                Write-Warning "winget install failed: $_"
                Write-Host "Please install Python manually from https://www.python.org/downloads/ and re-run this script."
                exit 1
            }
        } else {
            Write-Host "Please install Python manually from https://www.python.org/downloads/ and re-run this script."
            exit 1
        }
    } else {
        $open = Read-Host "Open Python download page in your browser? [Y/n]"
        $open = $open.Trim(); if ($open -eq '') { $open = 'Y' }
        if ($open -match '^[Yy]') { Start-Process "https://www.python.org/downloads/" }
        Write-Host "After installing Python, re-run this script."; exit 1
    }
}

# Create venv and install requirements
if (-not (Test-Path $VenvDir)) {
    $createVenv = Read-Host "Create virtualenv at $VenvDir and install requirements from requirements.txt? [Y/n]"
    $createVenv = $createVenv.Trim(); if ($createVenv -eq '') { $createVenv = 'Y' }
    if ($createVenv -match '^[Yy]') {
        Write-Host "Creating virtualenv..."
        & python -m venv "$VenvDir"
        $pip = Join-Path $VenvDir 'Scripts\pip.exe'
        if (Test-Path $pip -and (Test-Path (Join-Path (Get-Location) 'requirements.txt'))) {
            Write-Host "Installing requirements..."
            & $pip install --upgrade pip
            & $pip install -r (Join-Path (Get-Location) 'requirements.txt')
        } else {
            Write-Host "requirements.txt not found or pip missing in venv. Skipping pip install."
        }
    }
} else {
    Write-Host "Virtualenv already exists at $VenvDir"
}

Write-Host "Registering scheduled task '$TaskName' to run: $ScriptPath"

$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$ScriptPath`""
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId $User -RunLevel Highest

try {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Force
    Write-Host "Scheduled task registered."
} catch {
    Write-Error "Failed to register scheduled task: $_"
    exit 1
}

# Optionally run the wrapper now
$runNow = Read-Host "Run the wrapper script now (this will start the process interactively)? [y/N]"
$runNow = $runNow.Trim(); if ($runNow -eq '') { $runNow = 'N' }
if ($runNow -match '^[Yy]') {
    Write-Host "Starting: $ScriptPath"
    Start-Process -FilePath $ScriptPath -WorkingDirectory (Split-Path -Parent $ScriptPath)
}
