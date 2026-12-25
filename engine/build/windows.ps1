# Run on a dedicated Windows x64 build host with a synced Android emu-dev tree.
param([Parameter(Mandatory)][string]$Source,[Parameter(Mandatory)][string]$Output)
$ErrorActionPreference='Stop'
$root=(Resolve-Path $Source).Path
if (!(Test-Path "$root/hardware/generic/goldfish/emulator") -or !(Test-Path "$root/external/qemu")) {throw 'Expected full emu-dev workspace'}
New-Item -ItemType Directory -Force -Path $Output | Out-Null
$out=(Resolve-Path $Output).Path
Push-Location $root
try {
    $target='//hardware/generic/goldfish/emulator:release'
    $bazel=Join-Path $root 'prebuilts/bazel/windows-x86_64/bazel.exe'
    if(!(Test-Path $bazel)){$bazel=(Get-Command bazel -ErrorAction Stop).Source}
    & $bazel build --config release --jobs=3 $target
    if ($LASTEXITCODE) { throw 'Emulator build failed' }
    $files = @(& $bazel cquery --config release --output=files $target | Where-Object {$_ -match '\.zip$'})
    if ($LASTEXITCODE -or $files.Count -ne 1) { throw 'Expected a single release archive' }
    Copy-Item -LiteralPath $files[0] -Destination "$out/engine.zip"
    Get-FileHash "$out/engine.zip" -Algorithm SHA256 | ConvertTo-Json | Set-Content "$out/engine.json"
    git -C external/qemu rev-parse HEAD | Set-Content "$out/qemu-revision.txt"
    if ($LASTEXITCODE) {throw 'Missing QEMU revision'}
} finally {Pop-Location}
