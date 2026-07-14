$ErrorActionPreference = "Stop"

$WorkspaceRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $WorkspaceRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "未找到 Python 环境。请先创建 .venv 并运行 .\tools\setup.ps1"
}

Push-Location $WorkspaceRoot
try {
    & $Python -m apps.ssvep_online --device mock @args
    $ExitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $ExitCode
