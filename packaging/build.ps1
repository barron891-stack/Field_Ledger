$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

python packaging\make_icon.py
python packaging\write_version.py
if (Test-Path "data\grabber.sqlite") {
    python packaging\make_starter.py
}
python -m PyInstaller --noconfirm --clean packaging\PokeForceGrabber.spec

$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $iscc) {
    throw "Inno Setup 6 is not installed. Install it, then run packaging\build.ps1 again."
}

& $iscc packaging\installer.iss
Write-Host "Installer: $root\dist\PokeForceWikiGrabberSetup.exe"
