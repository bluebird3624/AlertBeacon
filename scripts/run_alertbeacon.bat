@echo off
:: Wrapper for running AlertBeacon on Windows from the `scripts` directory.
:: It discovers the project root as the parent of the scripts folder.

SETLOCAL

REM Determine project root (parent of the scripts directory)
SET SCRIPT_DIR=%~dp0
PUSHD "%SCRIPT_DIR%.."

IF EXIST "venv\Scripts\activate.bat" (
    call "venv\Scripts\activate.bat"
)

python main.py

POPD
ENDLOCAL
