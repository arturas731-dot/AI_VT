$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$Candidates = @()
if ($env:AI_VT_PYTHON) { $Candidates += $env:AI_VT_PYTHON }
if ($env:CONDA_PREFIX) { $Candidates += (Join-Path $env:CONDA_PREFIX "python.exe") }
if ($env:USERPROFILE) {
    $Candidates += (Join-Path $env:USERPROFILE "miniconda3\envs\ai_vtuber\python.exe")
}
$PythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
if ($PythonCommand) { $Candidates += $PythonCommand.Source }
$Python = $Candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1

if (-not $Python) {
    Write-Host "ERROR: Python was not found. Activate ai_vtuber or set AI_VT_PYTHON." -ForegroundColor Red
    exit 1
}

Write-Host "Using Python: $Python" -ForegroundColor Gray
& $Python -c "import sys; print('Python:', sys.version.split()[0]); sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Python 3.11 or newer is required." -ForegroundColor Red
    exit 1
}

Write-Host "`n=== Compilation Check ===" -ForegroundColor Cyan
& $Python -m compileall -q src tests integration_tests
if ($LASTEXITCODE -ne 0) { Write-Host "Compilation failed." -ForegroundColor Red; exit 1 }
Write-Host "Compilation successful." -ForegroundColor Green

# Disable speech output during automated tests.
$PreviousDisableTts = $env:AI_VT_DISABLE_TTS
$TestFailure = $null

try {
    $env:AI_VT_DISABLE_TTS = "1"

    Write-Host "`n=== Unit Tests ===" -ForegroundColor Cyan
    & $Python -m unittest discover -s tests -v

    if ($LASTEXITCODE -ne 0) {
        $TestFailure = "Unit tests failed."
    }
    else {
        Write-Host "`n=== Ollama Integration Tests ===" -ForegroundColor Cyan
        & $Python -m unittest discover -s integration_tests -v

        if ($LASTEXITCODE -ne 0) {
            $TestFailure = "Integration tests failed."
        }
    }
}
finally {
    # Restore the original environment variable.
    if ($null -eq $PreviousDisableTts) {
        Remove-Item Env:AI_VT_DISABLE_TTS -ErrorAction SilentlyContinue
    }
    else {
        $env:AI_VT_DISABLE_TTS = $PreviousDisableTts
    }
}

if ($TestFailure) {
    Write-Host $TestFailure -ForegroundColor Red
    exit 1
}

Write-Host "`n========================================" -ForegroundColor Green
Write-Host " ALL CHECKS PASSED SUCCESSFULLY!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green