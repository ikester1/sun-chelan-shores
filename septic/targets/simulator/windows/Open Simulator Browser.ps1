param([ValidateSet('station','phone')][string]$Page='station')
$ErrorActionPreference='Stop'
# Resolve the user's default browser; never select a particular browser for them.
$choice=Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice'
$command=(Get-Item ('Registry::HKEY_CLASSES_ROOT\'+$choice.ProgId+'\shell\open\command')).GetValue('')
if($command -notmatch '^"([^"]+)"'){throw 'Cannot identify the default browser executable'}
$browser=$Matches[1]
# The phone page requires a click to create a real popup without normal-tab minimum widths.
$url=if($Page -eq 'phone'){'http://localhost:8088/phone-launch'}else{'http://localhost:8088/simulator'}
if([IO.Path]::GetFileName($browser) -eq 'firefox.exe'){
    Start-Process -FilePath $browser -ArgumentList @('-new-window',$url)
}elseif([IO.Path]::GetFileName($browser) -in @('chrome.exe','msedge.exe','brave.exe')){
    Start-Process -FilePath $browser -ArgumentList @('--new-window',$url)
}else{
    Start-Process $url
}
Write-Output "Opened $Page in the default external browser"
