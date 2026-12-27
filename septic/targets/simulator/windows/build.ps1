param([switch]$ReviewGuides, [string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
$septic = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).ProviderPath
$cache = Join-Path $env:LOCALAPPDATA 'SunChelanBuild'
$downloads = Join-Path $cache 'downloads'
New-Item -ItemType Directory -Force $downloads | Out-Null
$deps = Get-Content (Join-Path $PSScriptRoot 'dependencies.json') -Raw | ConvertFrom-Json
# Downloads are reproducible external inputs, verified before extraction/execution.
function Get-VerifiedInput($item, $name) {
    $file = Join-Path $downloads $name
    if (-not (Test-Path $file)) { Invoke-WebRequest $item.url -OutFile $file }
    if ((Get-FileHash $file -Algorithm SHA256).Hash.ToLower() -ne $item.sha256) { throw "Input checksum mismatch: $name" }
    return $file
}
$pythonZip = Get-VerifiedInput $deps.python 'python-3.12.10-embed-amd64.zip'
$zoneWheel = Get-VerifiedInput $deps.tzdata 'tzdata-2026.6-py2.py3-none-any.whl'
$compilerSetup = Get-VerifiedInput $deps.compiler 'inno-setup-6.7.4.exe'
$python = Join-Path $cache 'Python312'
if (-not (Test-Path (Join-Path $python 'python.exe'))) { Expand-Archive -Path $pythonZip -DestinationPath $python }
$compiler = Join-Path $cache 'Inno674'
if (-not (Test-Path (Join-Path $compiler 'ISCC.exe'))) {
    if ((Get-AuthenticodeSignature $compilerSetup).Status -ne 'Valid') { throw 'Compiler installer signature is not valid' }
    $process = Start-Process $compilerSetup -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/CURRENTUSER',"/DIR=$compiler" -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw 'Compiler installation failed' }
}
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $septic 'dist\windows' }
$argsForBuild = @('-X','utf8',(Join-Path $PSScriptRoot 'build.py'),'--python-zip',$pythonZip,'--tzdata-wheel',$zoneWheel,'--iscc',(Join-Path $compiler 'ISCC.exe'),'--output',$OutputDirectory)
if ($ReviewGuides) { $argsForBuild += '--allow-stale-guides' }
& (Join-Path $python 'python.exe') @argsForBuild
if ($LASTEXITCODE) { throw 'Windows package build failed' }
