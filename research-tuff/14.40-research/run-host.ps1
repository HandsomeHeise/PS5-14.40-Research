# Starts the harness in an elevated shell. DNS on 53 needs it on Windows.
# Usage:  powershell -ExecutionPolicy Bypass -File .\run-host.ps1
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Host "[!] not elevated - DNS on port 53 and HTTPS on 443 will fail" -ForegroundColor Yellow
  Write-Host "    re-run from an Administrator PowerShell, or use --dns-port 5353 --https-port 8443" -ForegroundColor DarkGray
}

python .\tools\ps5_guide_host.py --http-port 8080 @args
