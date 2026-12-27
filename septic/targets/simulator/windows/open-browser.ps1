param([Parameter(Mandatory=$true)][string]$Url, [switch]$Describe)
$ErrorActionPreference = 'Stop'
$address = [Uri]$Url
if ($address.Scheme -ne 'http' -or -not $address.IsLoopback -or $address.AbsolutePath -notin @('/welcome','/simulator')) {
    throw 'Expected the local simulator address'
}
$plan = @{ mode='default'; url=$Url }
try {
    Add-Type -AssemblyName System.Windows.Forms
    $area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    $choice = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice'
    $command = (Get-Item "Registry::HKEY_CLASSES_ROOT\$($choice.ProgId)\shell\open\command").GetValue('')
    if ($command -match '^\s*"([^"]+)"') { $exe = $Matches[1] }
    elseif ($command -match '^\s*(\S+)') { $exe = $Matches[1] }
    $browser = [IO.Path]::GetFileNameWithoutExtension($exe).ToLowerInvariant()
    if ($browser -in @('msedge','chrome','firefox') -and (Test-Path -LiteralPath $exe -PathType Leaf)) {
        # Preserve full-work-area equipment proportions, without the hidden list.
        $reference = [Math]::Max(200, $area.Height - 100)
        $diagram = [Math]::Max(115, [Math]::Min(165, $reference * .17))
        $station = 310
        $width = [Math]::Max(320, $area.Width - 32)
        $stationRows = $station + 28
        if ($width -le 790) { $diagram=135; $stationRows=480 }
        # 116px for header/controls/disclosure/gaps, plus 100px browser furniture.
        $height = [Math]::Min($area.Height - 24, [Math]::Ceiling($diagram + $stationRows + 216))
        $page = [UriBuilder]$address
        $page.Query = 'simulator-window=1'
        $argsForBrowser = @('--new-window', $page.Uri.AbsoluteUri)
        if ($browser -eq 'firefox') { $argsForBrowser += @('--width',"$width",'--height',"$height") }
        else { $argsForBrowser += "--window-size=$width,$height" }
        $plan = @{ mode='window'; url=$page.Uri.AbsoluteUri; executable=$exe; browser=$browser;
            width=$width; height=$height; left=$area.Left+16; top=$area.Top+16; arguments=$argsForBrowser }
    }
} catch { $plan = @{ mode='default'; url=$Url } }
if ($Describe) { $plan | ConvertTo-Json -Depth 3; exit 0 }
if ($plan.mode -eq 'window') {
    $opened = $false
    try {
        # Existing browser processes can ignore initial-size flags. Resize only a
        # newly created matching simulator window; never touch a pre-existing tab.
        Add-Type @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
public static class SimulatorWindow {
    delegate bool Visitor(IntPtr h, IntPtr p);
    [DllImport("user32.dll")] static extern bool EnumWindows(Visitor v, IntPtr p);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder t, int n);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint p);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int n);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr z, int x, int y, int w, int d, uint flags);
    [StructLayout(LayoutKind.Sequential)] struct Rect { public int Left,Top,Right,Bottom; }
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out Rect r);
    public static long[] Visible() {
        var list=new List<long>();
        EnumWindows((h,p)=>{if(IsWindowVisible(h))list.Add(h.ToInt64());return true;},IntPtr.Zero);
        return list.ToArray();
    }
    public static bool Matches(long value, string browser) {
        var h=new IntPtr(value);var title=new StringBuilder(1024);uint pid;
        GetWindowText(h,title,title.Capacity);GetWindowThreadProcessId(h,out pid);
        try { return title.ToString().StartsWith("Septic System Simulator") && Process.GetProcessById((int)pid).ProcessName.Equals(browser,StringComparison.OrdinalIgnoreCase); }
        catch { return false; }
    }
    public static bool Size(long value,int x,int y,int w,int h) {
        var window=new IntPtr(value);ShowWindow(window,9);
        Rect rect;
        return SetWindowPos(window,IntPtr.Zero,x,y,w,h,0x0004|0x0010) && GetWindowRect(window,out rect) && rect.Right-rect.Left==w && rect.Bottom-rect.Top==h;
    }
}
'@
        $before = @([SimulatorWindow]::Visible())
        Start-Process -FilePath $plan.executable -ArgumentList $plan.arguments
        $opened = $true
        for ($attempt=0; $attempt -lt 80; $attempt++) {
            $created = @([SimulatorWindow]::Visible() | Where-Object { $_ -notin $before -and [SimulatorWindow]::Matches($_,$plan.browser) })
            if ($created.Count -gt 1) { break } # Ambiguous ownership: do not move either.
            if ($created.Count -eq 1) {
                $sized = [SimulatorWindow]::Size($created[0],$plan.left,$plan.top,$plan.width,$plan.height)
                @{sized=$sized; width=$plan.width; height=$plan.height} | ConvertTo-Json -Compress
                exit 0
            }
            Start-Sleep -Milliseconds 100
        }
        exit 0 # It opened; do not open a duplicate if sizing was refused/unavailable.
    } catch {
        if ($opened) { exit 0 }
        Write-Warning 'Compact browser launch unavailable; using the default browser.'
    }
}
Start-Process -FilePath $Url
