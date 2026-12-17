# Use only on a disposable Windows runner. No local development environment on PATH.
$ErrorActionPreference = 'Stop'
$target = Join-Path $env:RUNNER_TEMP 'Scubadive test install'
$setup = (Resolve-Path 'dist/Scubadive-Setup-x64.exe').Path
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
Remove-Item Env:PYTHONPATH, Env:PYTHONHOME, Env:VIRTUAL_ENV, Env:TESSDATA_PREFIX -ErrorAction SilentlyContinue
Set-Location $env:RUNNER_TEMP

function Invoke-CheckedProcess([string]$Executable, [string]$Arguments) {
    $process = Start-Process -FilePath $Executable -ArgumentList $Arguments -Wait -PassThru
    if ($process.ExitCode -ne 0) {
        $log = Join-Path $env:TEMP 'Scubadive-check.log'
        if (Test-Path $log) {
            Get-Content $log | ForEach-Object { Write-Host "::error::$_" }
        }
        throw "$Executable failed with exit code $($process.ExitCode)"
    }
}

Invoke-CheckedProcess $setup "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$target`""
$exe = Join-Path $target 'Scubadive.exe'
Invoke-CheckedProcess $exe '--check-install'
$startMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'Scubadive'
foreach ($name in 'Scubadive', 'Scubadive with Ollama') {
    if (!(Test-Path (Join-Path $startMenu "$name.lnk"))) { throw "Missing shortcut for $name" }
}
$app = Start-Process -FilePath $exe -PassThru
for ($i = 0; $i -lt 40; $i++) {
    $app.Refresh()
    if ($app.HasExited -or $app.MainWindowTitle -eq 'Scubadive') { break }
    Start-Sleep -Milliseconds 500
}
if ($app.HasExited -or $app.MainWindowTitle -ne 'Scubadive' -or !$app.Responding) {
    throw 'The installed application did not open a responsive window'
}
$app.CloseMainWindow() | Out-Null
if (!$app.WaitForExit(5000)) {
    # Say whether shutdown is slow or stuck before failing.
    $exited = $app.WaitForExit(25000)
    $windows = (Get-Process -Id $app.Id -ErrorAction SilentlyContinue).MainWindowTitle
    throw "The installed app did not exit within 5 s (exited within 30 s: $exited, main window: '$windows')"
}
Invoke-CheckedProcess (Join-Path $target 'unins000.exe') '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
if (Test-Path $exe) { throw 'Uninstall left the program in place' }
