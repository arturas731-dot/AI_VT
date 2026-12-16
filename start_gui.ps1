
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

# Main application: Python 3.13.
$DefaultPython = "E:\AI_VT_envs\sac_probe313\python.exe"

if ($env:AI_VT_PYTHON) {
    $Python = $env:AI_VT_PYTHON
}
else {
    $Python = $DefaultPython
}

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Host "ERROR: Python not found: $Python" -ForegroundColor Red
    exit 1
}

$PythonDirectory = Split-Path -Parent $Python

$env:PATH = @(
    $PythonDirectory
    (Join-Path $PythonDirectory "Library\bin")
    (Join-Path $PythonDirectory "DLLs")
    $env:PATH
) -join [System.IO.Path]::PathSeparator

$env:CT2_USE_MKL = "1"

if (-not $env:AI_VT_TTS_PYTHON) {
    $env:AI_VT_TTS_PYTHON = "E:\AI_VT_envs\sac_tts314\python.exe"
}

Write-Host "Starting AI VT Assistant GUI..." -ForegroundColor Cyan

& $Python -c "import sys; print('Using Python:', sys.executable); print('Version:', sys.version.split()[0]); sys.exit(0 if sys.version_info[:2] == (3, 13) else 1)"

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Python 3.13 is required." -ForegroundColor Red
    exit 1
}

Write-Host "CTranslate2 MKL: $env:CT2_USE_MKL"
Write-Host "TTS Python: $env:AI_VT_TTS_PYTHON"

& $Python -m src.gui
exit $LASTEXITCODE
