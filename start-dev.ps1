$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting FastAPI backend on http://127.0.0.1:8000..." -ForegroundColor Cyan
$backend = Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" `
  -ArgumentList "-m", "uvicorn", "main:app", "--app-dir", "$root\backend", "--host", "127.0.0.1", "--port", "8000", "--reload" `
  -PassThru

Write-Host "Starting Next.js frontend on http://localhost:3000..." -ForegroundColor Cyan
$frontend = Start-Process -FilePath "npm.cmd" `
  -ArgumentList "run", "dev" `
  -WorkingDirectory "$root\frontend" `
  -PassThru

Write-Host "Both servers launched. Press Ctrl+C or close the spawned windows to stop." -ForegroundColor Green
Wait-Process -Id $backend.Id, $frontend.Id
