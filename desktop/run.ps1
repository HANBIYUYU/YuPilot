# YuPilot desktop launcher.
# Older invocations of `electron .` crashed on this machine; the working form is
# `electron --no-sandbox main.js` (flags before the entry, single-file entry).
# Usage:  powershell -ExecutionPolicy Bypass -File .\run.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$exe = Join-Path $PSScriptRoot 'node_modules\electron\dist\electron.exe'
if (-not (Test-Path $exe)) {
    throw "electron binary not found: $exe`nrun: pnpm install"
}

Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$env:ELECTRON_ENABLE_LOGGING = '1'
Remove-Item .\electron-startup.log -ErrorAction SilentlyContinue

Write-Host "starting: $exe --no-sandbox main.js"
$process = Start-Process -FilePath $exe -ArgumentList @('--no-sandbox', 'main.js') -PassThru `
    -RedirectStandardOutput .\electron-stdout.log -RedirectStandardError .\electron-stderr.log
Write-Host "pid: $($process.Id)"

$deadline = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 500
    $process.Refresh()
    if ($process.HasExited) { break }
    if ($process.MainWindowHandle -ne 0) { break }
}

$process.Refresh()
if ($process.HasExited) {
    Write-Host "EXITED before showing a window"
} else {
    Write-Host "RUNNING, window: '$($process.MainWindowTitle)'"
}

Write-Host ''
foreach ($file in @('electron-startup.log', 'electron-stderr.log')) {
    if (Test-Path $file) {
        Write-Host "--- $file ---"
        Get-Content $file -Tail 20
    }
}
