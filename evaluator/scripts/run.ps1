# 启动脚本：在仓库根目录运行 `pwsh evaluator/scripts/run.ps1 --output evaluator/results/baseline.json`
# 把 evaluator 放进模块搜索路径，运行 python -m cs_evaluator；参数原样转交，退出码原样返回。
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if ($env:PYTHONPATH) {
    $env:PYTHONPATH = "$root$([System.IO.Path]::PathSeparator)$($env:PYTHONPATH)"
} else {
    $env:PYTHONPATH = $root
}
python -m cs_evaluator @args
exit $LASTEXITCODE
