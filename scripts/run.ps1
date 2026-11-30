param(
  [switch]$Lab,
  [switch]$ApiOnly
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = $env:PYTHON_BIN
if (-not $Python) {
  if (Get-Command py -ErrorAction SilentlyContinue) { $Python = "py -3" }
  elseif (Get-Command python -ErrorAction SilentlyContinue) { $Python = "python" }
  else { throw "Python not found. Install Python 3.10+ and retry." }
}

function Invoke-Python {
  param([Parameter(ValueFromRemainingArguments = $true)] $Args)
  if ($Python -eq "py -3") { & py -3 @Args } else { & $Python @Args }
}

if (-not (Test-Path ".venv")) {
  Write-Host "[verifly] Creating virtualenv..."
  Invoke-Python -m venv .venv
}

$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$VenvPip = Join-Path $Root ".venv\Scripts\pip.exe"

Write-Host "[verifly] Installing Python dependencies..."
& $VenvPip install -U pip wheel | Out-Null
& $VenvPip install -e ".[dev]"

Write-Host "[verifly] Ensuring model weights..."
& $VenvPython scripts\download_models.py

New-Item -ItemType Directory -Force -Path "backend\data\artifacts" | Out-Null

if ($Lab) {
  Write-Host "[verifly] Starting cv2 YOLO lab harness..."
  & $VenvPython scripts\lab_webcam.py
  exit $LASTEXITCODE
}

if (-not $env:VERIFLY_API_KEY) { $env:VERIFLY_API_KEY = "change-me-in-production" }
$HostName = if ($env:VERIFLY_HOST) { $env:VERIFLY_HOST } else { "0.0.0.0" }
$Port = if ($env:VERIFLY_PORT) { $env:VERIFLY_PORT } else { "8000" }

Write-Host "[verifly] Starting API on http://${HostName}:${Port}"
$api = Start-Process -PassThru -NoNewWindow -FilePath (Join-Path $Root ".venv\Scripts\uvicorn.exe") `
  -ArgumentList @("backend.app.main:app", "--host", $HostName, "--port", $Port, "--reload")

try {
  if ($ApiOnly) {
    Wait-Process -Id $api.Id
    exit 0
  }

  if (Get-Command npm -ErrorAction SilentlyContinue) {
    if (-not (Test-Path "node_modules")) {
      Write-Host "[verifly] Installing frontend dependencies..."
      npm install
    }
    if (-not $env:VITE_LIVENESS_API_URL) { $env:VITE_LIVENESS_API_URL = "http://127.0.0.1:$Port" }
    if (-not $env:VITE_LIVENESS_API_KEY) { $env:VITE_LIVENESS_API_KEY = $env:VERIFLY_API_KEY }
    Write-Host "[verifly] Starting Vite UI..."
    npm run dev
  } else {
    Write-Host "[verifly] npm not found — API only"
    Wait-Process -Id $api.Id
  }
}
finally {
  if ($api -and -not $api.HasExited) {
    Stop-Process -Id $api.Id -Force -ErrorAction SilentlyContinue
  }
}
