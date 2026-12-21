# Builds standalone Windows executable: dist\OSINT-SOUL.exe
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"
$PyInstallerExe = Join-Path $Root ".venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $PythonExe)) {
    Write-Host "[OSINT SOUL] Virtual environment not found. Creating .venv..." -ForegroundColor Cyan
    python -m venv .venv
    & $PythonExe -m pip install --upgrade pip
    & $PythonExe -m pip install -r requirements-dev.txt
}

if (-not (Test-Path $PyInstallerExe)) {
    Write-Host "[OSINT SOUL] Installing PyInstaller into .venv..." -ForegroundColor Cyan
    & $PythonExe -m pip install pyinstaller
}

$IconPath = Join-Path $Root "assets\app_icon.ico"
if (-not (Test-Path $IconPath)) {
    Write-Host "[OSINT SOUL] Generating application icon..." -ForegroundColor Cyan
    & $PythonExe scripts\generate_icon.py
}

Write-Host "[OSINT SOUL] Building dist\OSINT-SOUL.exe ..." -ForegroundColor White
& $PyInstallerExe --noconfirm --clean osint_soul.spec

$OutExe = Join-Path $Root "dist\OSINT-SOUL.exe"
if (Test-Path $OutExe) {
    $SizeMB = [math]::Round((Get-Item $OutExe).Length / 1MB, 2)
    Write-Host "[OSINT SOUL] Build complete: $OutExe ($SizeMB MB)" -ForegroundColor Green
} else {
    throw "Build finished without producing $OutExe"
}
