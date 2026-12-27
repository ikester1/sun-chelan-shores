# Run the real published installer only on a disposable GitHub-hosted runner.
param([Parameter(Mandatory=$true)][string]$Installer)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'Production installer acceptance is restricted to a disposable GitHub-hosted runner.'
}
$work = Join-Path $env:RUNNER_TEMP 'sun-chelan-windows-release-acceptance'
$install = Join-Path $work 'installed'
$data = Join-Path $env:LOCALAPPDATA 'SunChelan/SepticSimulator'
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Sun Chelan Shores Septic Simulator'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{7647A50F-EB7F-49B6-8BFD-A824CA4942B7}_is1'
$versionKey = 'HKCU:\Software\SunChelan\SimulatorVersions\{7647A50F-EB7F-49B6-8BFD-A824CA4942B7}_is1'
$version = (Get-Content septic/targets/simulator/distribution.json | ConvertFrom-Json).version
$results = [System.Collections.Generic.List[string]]::new()
foreach ($path in @($work,$data,$menu,$key,$versionKey)) {
    if (Test-Path $path) { throw "Not a clean acceptance machine: $path" }
}
if (Get-ChildItem $desktop -Filter 'Sun Chelan Shores Septic Simulator*.lnk' -ErrorAction SilentlyContinue) { throw 'Existing simulator desktop shortcut' }
New-Item -ItemType Directory -Path $work | Out-Null
function Passed([string]$message) { $results.Add($message); Write-Output "PASS: $message" }
function Setup([string]$label,[bool]$replace=$false) {
    $arguments = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/DIR=`"$install`"","/LOG=`"$work\$label.log`"")
    if ($replace) { $arguments += '/REPLACE=YES' }
    $process = Start-Process -FilePath $Installer -ArgumentList $arguments -Wait -PassThru
    return $process.ExitCode
}
function Wait-Until([scriptblock]$condition,[string]$description) {
    for ($i=0; $i -lt 120; $i++) { if (& $condition) { return }; Start-Sleep -Milliseconds 500 }
    throw "Timed out: $description"
}
function Open-Link([string]$path) {
    if (!(Test-Path $path)) { throw "Shortcut missing: $path" }
    Start-Process -FilePath $path
}
function Wait-Running {
    Wait-Until {
        try {
            $instance = Get-Content (Join-Path $data 'instance.json') -ErrorAction Stop | ConvertFrom-Json
            $null = Invoke-RestMethod "$($instance.url)/api/simulation-control" -TimeoutSec 2
            $true
        } catch { $false }
    } 'simulator startup'
}
function Wait-Stopped {
    Wait-Until { !(Test-Path (Join-Path $data 'instance.json')) } 'simulator shutdown'
}
function Uninstall([string]$label) {
    $uninstaller = Join-Path $install 'unins000.exe'
    if (!(Test-Path $uninstaller)) { throw 'Uninstaller missing' }
    $process = Start-Process $uninstaller -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/LOG=`"$work\$label.log`"") -Wait -PassThru
    if ($process.ExitCode) { throw "Uninstaller failure: $($process.ExitCode)" }
    Wait-Until { !(Test-Path $data) -and !(Test-Path $key) -and !(Test-Path (Join-Path $install 'runtime/python.exe')) } 'complete uninstall'
    if (Test-Path $menu) { throw 'Start-menu group remains after uninstall' }
    if (Get-ChildItem $desktop -Filter 'Sun Chelan Shores Septic Simulator*.lnk' -ErrorAction SilentlyContinue) { throw 'Desktop shortcut remains after uninstall' }
}
try {
    if ((Setup 'install') -ne 0) { throw 'Initial install failed' }
    $payload = Get-Content (Join-Path $install 'package.json') | ConvertFrom-Json
    if ($payload.acceptance -or $payload.distribution_version -ne $version -or $payload.potentially_stale.Count) { throw 'Wrong production payload' }
    if ((Get-ItemProperty $key).DisplayVersion -ne [string]$version -or (Get-ItemProperty $versionKey).WindowsSimulatorVersion -ne $version) { throw 'Wrong registry version' }
    foreach ($property in $payload.sha256.PSObject.Properties) {
        $guide = Join-Path $install "app/docs/guides/$($property.Name)"
        $published = Join-Path 'guides' $property.Name
        if ((Get-FileHash $guide).Hash.ToLower() -ne $property.Value -or (Get-FileHash $published).Hash.ToLower() -ne $property.Value) { throw 'Bundled guide mismatch' }
    }
    Passed 'Production install, registered distribution and exact bundled guide hashes'
    $start = Join-Path $menu 'Sun Chelan Shores Septic Simulator.lnk'
    $stop = Join-Path $menu 'Stop Simulator.lnk'
    foreach ($name in @('Septic Simulator (full).lnk','Guides/HOA System and Operating Manual.lnk','Guides/Monitor User Guide.lnk','Guides/Monitor Installation and Service Guide.lnk','Uninstall.lnk')) {
        if (!(Test-Path (Join-Path $menu $name))) { throw "Start-menu shortcut missing: $name" }
    }
    $link = @(Get-ChildItem $desktop -Filter 'Sun Chelan Shores Septic Simulator*.lnk')
    if ($link.Count -ne 1) { throw 'Expected exactly one desktop shortcut' }
    Open-Link $start
    Wait-Running
    $instance = Get-Content (Join-Path $data 'instance.json') | ConvertFrom-Json
    $state = Invoke-RestMethod "$($instance.url)/api/simulation-control"
    if ($state.rate -ne 0 -or $state.occupied_homes -ne 4) { throw 'Unexpected fresh simulator state' }
    Open-Link $stop
    Wait-Stopped
    Open-Link $link[0].FullName
    Wait-Running
    Passed 'Actual Start-menu, Stop and desktop shortcut launch paths'
    $configPath = Join-Path $data 'lakeside/config.json'
    $before = (Get-FileHash $configPath).Hash
    if ((Setup 'declined') -eq 0) { throw 'Silent replacement without approval did not decline' }
    Wait-Running
    if ((Get-FileHash $configPath).Hash -ne $before) { throw 'Declined install changed settings' }
    Set-Content (Join-Path $data 'acceptance-preservation-marker.txt') 'retain on replacement'
    if ((Setup 'replacement' $true) -ne 0) { throw 'Approved replacement failed' }
    if (!(Test-Path (Join-Path $data 'acceptance-preservation-marker.txt')) -or (Get-FileHash $configPath).Hash -ne $before) { throw 'Replacement did not preserve data' }
    Passed 'Declined replacement preserves running installation; approved replacement preserves data'
    Open-Link $start
    Wait-Running
    Open-Link $stop
    Wait-Stopped
    Uninstall 'uninstall'
    Passed 'Explicit uninstall removes program, registry, shortcuts and simulator-owned data'
    if ((Setup 'reinstall') -ne 0) { throw 'Clean reinstall failed' }
    Open-Link $start
    Wait-Running
    $instance = Get-Content (Join-Path $data 'instance.json') | ConvertFrom-Json
    $intro = Invoke-RestMethod "$($instance.url)/api/introduction"
    if (!$intro.pending -or (Test-Path (Join-Path $data 'acceptance-preservation-marker.txt'))) { throw 'Clean reinstall reused previous data' }
    Open-Link $stop
    Wait-Stopped
    Uninstall 'final-uninstall'
    Passed 'Fresh reinstall offers first-visit introduction and leaves no previous data'
} finally {
    $results | Set-Content (Join-Path $work 'results.txt')
    $results | ForEach-Object { "- $_" } >> $env:GITHUB_STEP_SUMMARY
    "`nHosted Windows environment: $([Environment]::OSVersion.VersionString). Reboot and interactive consumer Windows 10/11 wizard acceptance are not claimed." >> $env:GITHUB_STEP_SUMMARY
    if (Test-Path (Join-Path $install 'unins000.exe')) {
        Start-Process (Join-Path $install 'unins000.exe') -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' -Wait
    }
}
