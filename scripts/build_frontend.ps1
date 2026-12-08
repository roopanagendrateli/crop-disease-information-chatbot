$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $Root "frontend")
npm ci
npm run build

$Public = Join-Path $Root "public"
if (Test-Path $Public) { Remove-Item $Public -Recurse -Force }
Copy-Item -Path (Join-Path $Root "frontend\out") -Destination $Public -Recurse
if (-not (Test-Path (Join-Path $Public "index.html"))) { throw "Static export missing index.html" }
Write-Host "Frontend exported to $Public"
