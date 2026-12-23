# BC Cloud: MorphoAgent 1.11.23.616, with nothing on the CSP's screen.
# The vendor setup (/VERYSILENT) still opens windows of its own:
#  - Install.bat in a black command window (certificates, MORPHO_Agent_Service),
#  - "Biometric Common SDK" (InnaITAPI.exe, NSIS) with /passive, which NSIS ignores: a wizard with "Next".
#    That SDK is for Precision biometric devices, not Morpho, and even with /S it asks to trust a
#    certificate, so BC Cloud closes it before it installs anything and does not install it,
#  - MFS100Driver.exe (Mantra MFS100 driver) with its Visual C++ runtimes, which can ask for a
#    missing vc_red.msi on PCs where an old runtime is damaged.
# So the setup runs on a separate, invisible desktop of the same user, and anything still waiting
# there after the setup is finished is closed, so the next package does not get error 1618.
$ErrorActionPreference = 'Continue'
$setup = Join-Path $PSScriptRoot 'MorphoAgentSetupUpdater.exe'
$args0 = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
function Say($t) { Write-Output ("{0:HH:mm:ss} {1}" -f (Get-Date), $t) }

$hidden = $false
try {
    Add-Type -ErrorAction Stop -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class BcHiddenDesktop {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct STARTUPINFO { public int cb; public string lpReserved; public string lpDesktop; public string lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2; public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError; }
    [StructLayout(LayoutKind.Sequential)]
    struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr CreateDesktop(string name, IntPtr dev, IntPtr mode, int flags, uint access, IntPtr sa);
    [DllImport("user32.dll")] public static extern bool CloseDesktop(IntPtr h);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool CreateProcess(string app, string cmd, IntPtr pa, IntPtr ta, bool inherit, uint flags,
        IntPtr env, string dir, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    public static IntPtr Desk = IntPtr.Zero;
    public static int Start(string name, string cmd, string dir) {
        Desk = CreateDesktop(name, IntPtr.Zero, IntPtr.Zero, 0, 0x10000000, IntPtr.Zero);
        if (Desk == IntPtr.Zero) throw new Exception("CreateDesktop " + Marshal.GetLastWin32Error());
        var si = new STARTUPINFO(); si.cb = Marshal.SizeOf(si); si.lpDesktop = "WinSta0\\" + name;
        PROCESS_INFORMATION pi;
        if (!CreateProcess(null, cmd, IntPtr.Zero, IntPtr.Zero, false, 0, IntPtr.Zero, dir, ref si, out pi))
            throw new Exception("CreateProcess " + Marshal.GetLastWin32Error());
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        return pi.dwProcessId;
    }
}
'@
    $id = [BcHiddenDesktop]::Start('BCCloudSetup', "`"$setup`" $args0", $PSScriptRoot)
    $s = Get-Process -Id $id
    $hidden = $true
    Say "running MorphoAgent setup on a hidden desktop (pid $id)"
} catch {
    Say "hidden desktop not available ($_), running normally"
    $s = Start-Process -FilePath $setup -ArgumentList $args0 -PassThru
}

function Close-Extras([switch]$all) {
    $names = @('InnaITAPI')
    if ($all) { $names += @('MFS100Driver', 'vcredist_x86', 'vcredist_x64', 'vcredist_x86_sp1', 'vcredist_x64_sp1') }
    foreach ($p in @(Get-Process -ErrorAction SilentlyContinue)) {
        $n = $p.ProcessName
        $hit = $names -contains $n -or ($all -and $n -like 'MFS100Driver*')
        if (-not $hit) { continue }
        Say "closing $n (pid $($p.Id))"
        try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch { Say "could not close it: $_" }
    }
}

$null = $s.Handle
while (-not $s.HasExited) { Close-Extras; Start-Sleep -Milliseconds 200 }
$rc = $s.ExitCode
if ($null -eq $rc) { $rc = 0 }
Say "setup exit $rc"

# Install.bat starts the SDK and the MFS100 driver with "start": give the driver up to 4 minutes to finish.
$until = (Get-Date).AddMinutes(4)
while ((Get-Date) -lt $until) {
    Close-Extras
    $busy = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -like 'MFS100Driver*' -or $_.ProcessName -like 'vcredist*' })
    if (-not $busy -and (Get-Date) -gt $until.AddMinutes(-3.5)) { break }
    Start-Sleep -Milliseconds 300
}
Close-Extras -all
if ($hidden) { [BcHiddenDesktop]::CloseDesktop([BcHiddenDesktop]::Desk) | Out-Null }
exit $rc
