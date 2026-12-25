param([Parameter(Mandatory)][string]$EmulatorDir,
      [Parameter(Mandatory)][string]$ImageDir,
      [Parameter(Mandatory)][string]$PlatformTools,
      [Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference='Stop'
if(Test-Path $Destination){throw 'Choose a new output directory'}
$map=@{'emulator'=$EmulatorDir; 'platform-tools'=$PlatformTools; 'system-images/android-33/default/x86_64'=$ImageDir}
foreach($check in @("$EmulatorDir/emulator.exe","$PlatformTools/adb.exe","$ImageDir/system.img","$ImageDir/userdata.img","$ImageDir/ramdisk.img")){
    if(!(Test-Path -LiteralPath $check -PathType Leaf)){throw "Missing $check"}
}
if(!(Test-Path "$ImageDir/kernel-ranchu*")){throw 'No ranchu kernel'}
foreach($name in $map.Keys){
    $target=Join-Path $Destination $name
    New-Item -ItemType Directory -Path $target -Force | Out-Null
    Copy-Item -Path (Join-Path $map[$name] '*') -Destination $target -Recurse
}
$base=(Resolve-Path $Destination).Path
Get-ChildItem $base -Recurse -File | ForEach-Object {
    [pscustomobject]@{path=$_.FullName.Substring($base.Length+1);sha256=(Get-FileHash -LiteralPath $_.FullName).Hash}
} | ConvertTo-Json | Set-Content "$base/runtime-manifest.json"
