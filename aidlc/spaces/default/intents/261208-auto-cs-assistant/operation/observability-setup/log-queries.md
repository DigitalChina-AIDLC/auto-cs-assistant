# 日志查询（本机 PowerShell）

按 Q1 的回答，本机版用 PowerShell 查询代替 CloudWatch Logs Insights。在仓库根目录运行。

## 数据位置

| 数据 | 位置 | 内容 | 保留 |
|---|---|---|---|
| 回合 trace 日志 | `backend/logs/turns-YYYYMMDD.jsonl`（被 `.gitignore` 忽略） | 每回合一行 JSON：`trace_id`、`route`、`status`、`result_code`、`latency_ms`、`red_line_hit`、`tool_calls`、`rule_version`（含模型标识）。不含用户消息和回复正文，参数已脱敏 | 7 天（`trace_recorder.py` 清理） |
| 评测结果文件 | `evaluator/results/*.json`（被忽略） | 每例每回合的发送文本、结果、回复正文、trace、`latency_stats`、不稳定用例 | 手动保留 |
| 启动日志 | 运行后端的终端 | 模式警告、启动信息 | 终端缓冲 |

## 查询

**1. 回合数与结果码分布**

```powershell
$j = Get-Content backend/logs/turns-*.jsonl | ForEach-Object { $_ | ConvertFrom-Json }
"turns=$($j.Count)"
$j | Group-Object result_code | Sort-Object Count -Descending | Format-Table Name, Count
```

**2. 调用模型的回合的 P95 延迟**（`route` 为 `triage`，其他路由的模型使用以评测的 `latency_stats.model_called` 为准）

```powershell
$l = ($j | Where-Object { $_.route -eq 'triage' } | Sort-Object latency_ms).latency_ms
$l[[math]::Min($l.Count - 1, [math]::Ceiling($l.Count * 0.95) - 1)]
```

**3. 模型不可用占比**（`UPSTREAM_TIMEOUT`、`UPSTREAM_RATE_LIMITED` 等上游错误码）

```powershell
$up = ($j | Where-Object { $_.result_code -like 'UPSTREAM_*' }).Count
"{0:P1}" -f ($up / [math]::Max(1, $j.Count))
```

**4. 单个回合的追踪**：用接口响应或评测结果里的 `trace_id`

```powershell
$j | Where-Object { $_.trace_id -eq '<trace_id>' } | ConvertTo-Json -Depth 5
```

**5. 回复里的风险等级措辞与规则结果不一致**（读评测结果文件，因为 trace 不含回复）

```powershell
$r = Get-Content evaluator/results/<文件>.json -Raw -Encoding utf8 | ConvertFrom-Json
foreach ($c in $r.results) { foreach ($t in $c.turn_outcomes) {
  if ($t.reply -and -not $t.result.risk_level -and $t.reply -match '(风险)?等级\s*(为|是)?\s*(红|黄|绿|RED|YELLOW|GREEN)') {
    "$($c.eval_case_id)#$($t.turn_index)" } } }
```

## 查询验证

在本阶段对现有数据运行过：

- 查询 1：`backend/logs` 里 89 个回合，结果码 OK 41、GUARD_BLOCKED 20、RED_LINE 12、UPSTREAM_TIMEOUT 8、CLARIFY 4、UPSTREAM_RATE_LIMITED 4。这个文件混合了多天的运行，包括 Build and Test 期间的模型限流与超时测试，所以上游错误占比不能当作模型可用性的度量，要看某一次评测运行。
- 查询 5：对 `baseline-nova-pro-1.json` 命中 1 个回合（CORE-14 第 1 回合），与 BUG-001 一致。早先试过更宽的匹配（只要回复含"红色"等词），会误伤 CORE-07 里问用户"灯是什么颜色"的澄清回复，所以现在的匹配要求"等级为 红/黄/绿"。这个匹配对换了说法的回复会漏报（例如"属于红色风险"），它是发现问题的辅助，不是证明没有问题。
