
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

# Preserve the current environment settings.
$PreviousPath = $env:PATH
$PreviousMkl = $env:CT2_USE_MKL
$PreviousDisableTts = $env:AI_VT_DISABLE_TTS

$PythonDirectory = Split-Path -Parent $Python
$TestFailure = $null

try {
    # Ensure Python 3.13 DLLs take priority.
    $env:PATH = @(
        $PythonDirectory
        (Join-Path $PythonDirectory "Library\bin")
        (Join-Path $PythonDirectory "DLLs")
        $PreviousPath
    ) -join [System.IO.Path]::PathSeparator

    $env:CT2_USE_MKL = "1"

    Write-Host "Using Python: $Python" -ForegroundColor Gray

    & $Python -c "import sys; print('Python:', sys.version.split()[0]); sys.exit(0 if sys.version_info[:2] == (3, 13) else 1)"

    if ($LASTEXITCODE -ne 0) {
        $TestFailure = "Python 3.13 is required."
    }

    if (-not $TestFailure) {
        Write-Host "`n=== Compilation Check ===" -ForegroundColor Cyan

        & $Python -m compileall -q src tests integration_tests

        if ($LASTEXITCODE -ne 0) {
            $TestFailure = "Compilation failed."
        }
        else {
            Write-Host "Compilation successful." -ForegroundColor Green
        }
    }

    if (-not $TestFailure) {
        # Disable speech output during automated tests.
        $env:AI_VT_DISABLE_TTS = "1"

        Write-Host "`n=== Unit Tests ===" -ForegroundColor Cyan

        & $Python -m unittest discover -s tests -v

        if ($LASTEXITCODE -ne 0) {
            $TestFailure = "Unit tests failed."
        }
    }

    if (-not $TestFailure) {
        Write-Host "`n=== Ollama Integration Tests ===" -ForegroundColor Cyan

        & $Python -m unittest discover -s integration_tests -v

        if ($LASTEXITCODE -ne 0) {
            $TestFailure = "Integration tests failed."
        }
    }
}
finally {
    # Restore the original environment variables.
    $env:PATH = $PreviousPath

    if ($null -eq $PreviousMkl) {
        Remove-Item Env:CT2_USE_MKL -ErrorAction SilentlyContinue
    }
    else {
        $env:CT2_USE_MKL = $PreviousMkl
    }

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

exit 0
