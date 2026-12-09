$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Test-PortListening([int]$Port) {
  $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
  return $null -ne $conn
}

$started = @()

if (Test-PortListening 8000) {
  Write-Host "FastAPI backend is already running on http://127.0.0.1:8000" -ForegroundColor Yellow
} else {
  Write-Host "Starting FastAPI backend on http://127.0.0.1:8000..." -ForegroundColor Cyan
  $started += Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "main:app", "--app-dir", "$root\backend", "--host", "127.0.0.1", "--port", "8000", "--reload" `
    -PassThru
}

if (Test-PortListening 3000) {
  Write-Host "Next.js frontend is already running on http://localhost:3000" -ForegroundColor Yellow
} else {
  Write-Host "Starting Next.js frontend on http://localhost:3000..." -ForegroundColor Cyan
  $started += Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev" `
    -WorkingDirectory "$root\frontend" `
    -PassThru
}

if ($started.Count -gt 0) {
  Write-Host "Servers ready. Close the spawned windows or press Ctrl+C to stop." -ForegroundColor Green
  Wait-Process -Id ($started | ForEach-Object { $_.Id })
}
