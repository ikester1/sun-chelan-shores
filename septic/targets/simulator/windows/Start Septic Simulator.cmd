@echo off
rem Open the browser UI; start the simulator in the default WSL distribution only if necessary.
powershell.exe -NoProfile -Command "try { $r = Invoke-RestMethod 'http://localhost:8088/api/simulation' -TimeoutSec 2; if ($r.enabled) { exit 0 } else { exit 1 } } catch { exit 1 }"
if errorlevel 1 (
  start "Septic monitor - WSL" wsl.exe --cd "%~dp0..\..\.." -- ./start_simulator
  powershell.exe -NoProfile -Command "$ready = $false; for ($i=0; $i -lt 30; $i++) { try { $r = Invoke-RestMethod 'http://localhost:8088/api/simulation' -TimeoutSec 1; if ($r.enabled) { $ready = $true; break } } catch {}; Start-Sleep -Seconds 1 }; if (-not $ready) { Write-Host 'The simulator did not start. Check the WSL monitor window.'; exit 1 }"
  if errorlevel 1 (
    pause
    exit /b 1
  )
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Open Simulator Browser.ps1" -Page station
