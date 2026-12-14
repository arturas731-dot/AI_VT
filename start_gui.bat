
@echo off
setlocal

cd /d "%~dp0"

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_gui.ps1"

set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo AI VT Assistant GUI failed to start.
    echo Exit code: %EXIT_CODE%
    pause
)

exit /b %EXIT_CODE%
