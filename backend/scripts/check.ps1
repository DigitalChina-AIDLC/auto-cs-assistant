# 本地检查脚本（cicd-pipeline.md）：在仓库根目录运行 `pwsh backend/scripts/check.ps1`
# 依次执行格式检查、lint、密钥扫描、单元与接口测试；任一步失败即返回非零。
$ErrorActionPreference = "Stop"
$steps = @(
    @("ruff", "format", "--check", "backend"),
    @("ruff", "check", "backend"),
    @("python", "backend/scripts/secret_scan.py"),
    @("python", "-m", "pytest", "backend/tests", "-q")
)
foreach ($step in $steps) {
    Write-Host ">> $($step -join ' ')"
    & $step[0] $step[1..($step.Length - 1)]
    if ($LASTEXITCODE -ne 0) {
        Write-Host "检查失败：$($step -join ' ')"
        exit $LASTEXITCODE
    }
}
Write-Host "全部检查通过"
