# 启动脚本：在仓库根目录运行 `pwsh backend/scripts/run.ps1 -Mode demo`
# 只监听 127.0.0.1；Mode 取 production（默认）、demo 或 test。
param(
    [ValidateSet("production", "demo", "test")]
    [string]$Mode = "production",
    [int]$Port = 8000
)
$env:APP_MODE = $Mode
$env:PORT = "$Port"
python -m uvicorn cs_backend.app:create_app --factory --host 127.0.0.1 --port $Port --app-dir backend
exit $LASTEXITCODE
