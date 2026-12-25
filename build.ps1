# Builds dist\Androlator\Androlator.exe, and the installer when Inno Setup is there.
param([string]$Version = "1.0.0")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install --disable-pip-version-check -r requirements.txt "pyinstaller>=6.10,<7"
if ($LASTEXITCODE) { exit 1 }
python -m PyInstaller --noconfirm --clean --windowed --name Androlator --paths . `
  --icon androlator\assets\androlator.ico --add-data "androlator\assets;androlator\assets" `
  installer\start.py
if ($LASTEXITCODE) { exit 1 }

$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
  "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
  & $iscc /Qp "/DVersion=$Version" installer\androlator.iss
  if ($LASTEXITCODE) { exit 1 }
} else {
  Write-Host "Inno Setup 6 was not found, so only the program was built."
}
