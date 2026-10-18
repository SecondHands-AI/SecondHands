param(
    [ValidateRange(1024, 65535)][int]$Port = 8766,
    [switch]$SkipBuild,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
$pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Set up Python first: uv sync --locked --extra vision --extra dashboard'
}
$listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listener) { throw "Port $Port is already in use. Choose another port with -Port." }
$bunCommand = Get-Command bun -ErrorAction SilentlyContinue
$bunPath = if ($bunCommand) { $bunCommand.Source } else { Join-Path $env:USERPROFILE '.bun/bin/bun.exe' }
if (-not $SkipBuild) {
    if (-not (Test-Path -LiteralPath $bunPath)) { throw 'Install Bun, or add it to PATH, then run this script again.' }
    & $bunPath install --cwd ui --frozen-lockfile
    if ($LASTEXITCODE -ne 0) { throw 'UI dependency installation failed.' }
    & $bunPath run --cwd ui build
    if ($LASTEXITCODE -ne 0) { throw 'The UI build failed.' }
}
if (-not (Test-Path -LiteralPath (Join-Path $projectRoot 'ui/dist/index.html'))) {
    throw 'The UI build is missing. Run the script without -SkipBuild.'
}
$env:SECONDHANDS_API_PORT = [string]$Port
$env:SECONDHANDS_SERVE_UI = '1'
$appUrl = "http://127.0.0.1:$Port"
Write-Host "Starting SecondHands at $appUrl. Press Ctrl+C to stop."
$logDirectory = Join-Path $projectRoot 'artifacts/app'
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
$stdout = Join-Path $logDirectory "service-$Port.log"
$stderr = Join-Path $logDirectory "service-$Port.errors.log"
$service = Start-Process -FilePath $pythonPath -ArgumentList '-m', 'secondhands.api' `
    -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput $stdout -RedirectStandardError $stderr
try {
    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        if ($service.HasExited) { throw "The service stopped. See $stderr" }
        try {
            $health = Invoke-RestMethod -Uri "$appUrl/api/health" -TimeoutSec 1
            if ($health.status -eq 'ok') { $ready = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 250
    }
    if (-not $ready) { throw "The service did not become ready. See $stderr" }
    Write-Host "SecondHands is ready: $appUrl"
    if (-not $NoBrowser) { Start-Process $appUrl }
    while (-not $service.HasExited) { Start-Sleep -Milliseconds 500 }
    if ($service.ExitCode -ne 0) { throw "The service stopped. See $stderr" }
} finally {
    if (-not $service.HasExited) {
        # A Windows virtual environment can start a child Python process.
        Get-CimInstance Win32_Process -Filter "ParentProcessId = $($service.Id)" |
            ForEach-Object { Stop-Process -Id $_.ProcessId -ErrorAction SilentlyContinue }
        Stop-Process -Id $service.Id -ErrorAction SilentlyContinue
    }
}
