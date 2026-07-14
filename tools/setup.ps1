$ErrorActionPreference = "Stop"

$WorkspaceRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $WorkspaceRoot ".venv\Scripts\python.exe"
$Requirements = Join-Path $WorkspaceRoot "apps\ssvep_online\requirements.txt"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "未找到 .venv。请先执行: py -3.11 -m venv .venv"
}

& $Python -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn
if ($LASTEXITCODE -ne 0) { throw "pip 升级失败（退出码 $LASTEXITCODE）" }
Push-Location (Split-Path -Parent $Requirements)
try {
    & $Python -m pip install -r $Requirements -i https://pypi.tuna.tsinghua.edu.cn/simple --trusted-host pypi.tuna.tsinghua.edu.cn
    if ($LASTEXITCODE -ne 0) { throw "依赖安装失败（退出码 $LASTEXITCODE）" }
} finally {
    Pop-Location
}

Write-Host "环境安装完成。先运行 .\tools\run_mock.ps1 --windowed --trials 2，再连接EEGO运行 .\tools\run.ps1"
