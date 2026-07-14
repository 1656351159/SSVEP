$ErrorActionPreference = "Stop"

$WorkspaceRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $WorkspaceRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "未找到 Python 环境。请先创建 .venv 并运行 .\tools\setup.ps1"
}

Push-Location $WorkspaceRoot
try {
    $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
    & $Python -m pytest apps\ssvep_online\tests -q
    $ExitCode = $LASTEXITCODE
} finally {
    Remove-Item Env:PYTEST_DISABLE_PLUGIN_AUTOLOAD -ErrorAction SilentlyContinue
    Pop-Location
}
exit $ExitCode
