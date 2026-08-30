[CmdletBinding()]
param(
    [switch]$SkipBackend,
    [switch]$SkipFrontend
)

$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $repoRoot 'backend'
$frontendDir = Join-Path $repoRoot 'frontend'
$venvDir = Join-Path $backendDir '.venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'

function Require-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "未找到 $Name。请先安装并加入 PATH。"
    }
}

if (-not $SkipBackend) {
    Require-Command 'python'
    & python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
    if ($LASTEXITCODE -ne 0) {
        throw '后端需要 Python 3.12 或更高版本。'
    }
    if (-not (Test-Path $venvPython)) {
        Write-Host '创建后端虚拟环境：backend/.venv'
        & python -m venv $venvDir
    }
    Write-Host '安装后端运行与开发依赖…'
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -e "$backendDir[dev]"
}

if (-not $SkipFrontend) {
    Require-Command 'npm'
    if (-not (Test-Path (Join-Path $frontendDir 'package-lock.json'))) {
        throw '未找到 frontend/package-lock.json，不能执行可复现的 npm ci 安装。'
    }
    Write-Host '安装前端锁定依赖…'
    & npm --prefix $frontendDir ci
}

Write-Host '依赖安装完成。'
