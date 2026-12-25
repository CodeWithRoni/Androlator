param([Parameter(Mandatory)][string]$Runtime,
      [string]$Compiler=(Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
      [switch]$CheckOnly)
$ErrorActionPreference='Stop'
$base=(Resolve-Path -LiteralPath $Runtime).Path
$img='system-images\android-33\default\x86_64'
$paths=@('emulator\emulator.exe','platform-tools\adb.exe',"$img\system.img","$img\userdata.img","$img\ramdisk.img")
$paths+=if(Test-Path -LiteralPath "$base\$img\kernel-ranchu"){"$img\kernel-ranchu"}else{"$img\kernel-ranchu-64"}
$manifest=Get-Content -LiteralPath "$base\runtime-manifest.json" -Raw | ConvertFrom-Json
$checks=@{}
foreach($item in $manifest){
    if(!$item.path -or $checks.ContainsKey($item.path)){throw 'Duplicate or missing manifest path'}
    $checks[$item.path]=$item.sha256
}
foreach($path in $paths){
    if(!$checks.ContainsKey($path) -or !(Test-Path -LiteralPath "$base\$path" -PathType Leaf)){throw "Missing $path"}
}
$actual=@(Get-ChildItem -LiteralPath $base -File -Force -Recurse | Where-Object FullName -ne "$base\runtime-manifest.json")
if($actual.Count -ne $checks.Count){throw 'Runtime inventory mismatch'}
foreach($file in $actual){
    $relative=$file.FullName.Substring($base.Length+1)
    if((!$file.Length -and $paths -contains $relative) -or (Get-FileHash -LiteralPath $file.FullName).Hash -ne $checks[$relative]){throw "Invalid $relative"}
}
if($CheckOnly){return}
foreach($tool in @('Androlator.exe','androlatord.exe')){
    if(!(Test-Path -LiteralPath "$PSScriptRoot\..\..\dist\$tool")){throw "Missing desktop binary $tool"}
}
& "$base\platform-tools\adb.exe" version
if($LASTEXITCODE){throw 'ADB failed'}
& "$base\emulator\emulator.exe" -version
if($LASTEXITCODE){throw 'Emulator failed'}
& $Compiler '/DOffline=1' "/DRuntimeRoot=$base" "$PSScriptRoot\setup.iss"
if($LASTEXITCODE){throw 'ISCC failed'}
$setup=(Resolve-Path "$PSScriptRoot\..\..\installer\Androlator-Offline-x64.exe").Path
Get-FileHash -LiteralPath $setup -Algorithm SHA256 | Format-List
