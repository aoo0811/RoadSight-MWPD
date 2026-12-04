$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw "未找到虚拟环境：$pythonPath"
}

Set-Location -LiteralPath $projectRoot

Write-Host "启动后端：http://127.0.0.1:8000" -ForegroundColor Cyan
& $pythonPath -m uvicorn app.main:app --reload
