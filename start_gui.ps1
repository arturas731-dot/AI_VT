
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

# Find the project's Python environment.
$Candidates = @()

if ($env:AI_VT_PYTHON) {
    $Candidates += $env:AI_VT_PYTHON
}

if ($env:CONDA_PREFIX) {
    $Candidates += (Join-Path $env:CONDA_PREFIX "python.exe")
}

if ($env:USERPROFILE) {
    $Candidates += (
        Join-Path $env:USERPROFILE "miniconda3\envs\ai_vtuber\python.exe"
    )
}

$PythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue

if ($PythonCommand) {
    $Candidates += $PythonCommand.Source
}

$Python = $Candidates |
    Where-Object { $_ -and (Test-Path -LiteralPath $_) } |
    Select-Object -First 1

if (-not $Python) {
    Write-Host "ERROR: Python was not found." -ForegroundColor Red
    Write-Host "Check your ai_vtuber Conda environment."
    exit 1
}

Write-Host "Starting AI VT Assistant GUI..." -ForegroundColor Cyan

& $Python -c "import sys; print('Using Python:', sys.executable); print('Version:', sys.version.split()[0]); sys.exit(0 if sys.version_info >= (3, 11) else 1)"

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Python 3.11 or newer is required." -ForegroundColor Red
    exit 1
}

# Launch the desktop interface.
& $Python -m src.gui

exit $LASTEXITCODE
