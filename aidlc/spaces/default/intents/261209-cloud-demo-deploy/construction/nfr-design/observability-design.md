# 可观测性设计：云端演示

依据：`construction/nfr-requirements/observability-requirements.md`（NFR4.6、NFR4.7）、`security-requirements.md`（NFR4.5）、`requirements.md` 的 FR11、FR12。

规模：几个人、几天、没有人值守，所以只设计日志。没有仪表盘、告警、追踪、异常检测和服务水平目标（理由见 `observability-requirements.md`）。

## 日志管线

```
应用进程 ──每回合一行 JSON──▶ 标准输出 ──平台采集──▶ 云端日志存储（保留 3 天）
        └──同一行──▶ backend/logs/turns-YYYYMMDD.jsonl（容器内，随容器丢失，不依赖它）
```

| 决定 | 内容 | 满足 |
|---|---|---|
| 日志存储由基础设施代码显式创建 | 保留期设为 3 天；删除策略设为随环境删除；统一标识同其他资源。不让平台隐式创建，否则保留期和删除都不受控 | NFR4.6、NFR4.5 |
| 回合记录写到标准输出（FR12，后端的小改动） | 在回合记录的写入处，先把同一行 JSON 写到标准输出，再写文件。标准输出的写入不依赖日志目录是否存在、是否可写：目录未配置或文件写入失败时，标准输出仍要有这一行。文件里的内容、七天清理等现有行为不变 | NFR4.6；FR12.1 至 FR12.3 |
| 字段不变 | 沿用后端的 `TurnTrace`，不新增字段；参数已脱敏；不含用户消息正文和回复正文 | NFR4.7 |
| 不写凭证 | AWS 凭证不会进日志；`session_id` 会进日志，是已接受的例外 | NFR4.7、NFR1.6 |

FR12 的改动形状（只示意接口，不是实现；具体写法在 Code Generation 里）：

```python
def write(self, trace, now):
    line = <同现在写文件的那一行 JSON，不带结尾换行>
    print(line, flush=True)          # print 自己加换行；先写标准输出，不依赖 log_dir
    if self._log_dir is None:
        return
    <原有的写文件与清理，原有的异常处理不变>
```

验证（NFR4.6 的验收，FR12 的验收）：本机用 `APP_MODE=demo` 启动并发一个回合，标准输出出现一行 JSON，其 `trace_id` 与响应里的一致，文件里同样有这一行；`backend/scripts/check.ps1` 原有测试全部通过（该脚本跑后端 190 个加网页 14 个，共 204 个）。再加一个测试：`log_dir` 为 `None` 时标准输出仍有这一行（Code Generation 补写）。

## 看日志

- 在云端日志存储里按 `trace_id` 或 `result_code` 查，查询你临时写，不预置。
- 日志只有账号内被授权的人能读，不对公网开放。

## 为什么没有别的

- 没有仪表盘和告警：几个人用几天，没有人值守，告警发不给任何人。
- 没有追踪：单进程，回合内的工具调用用 `trace_id` 就能串。
- 没有费用监控：人定决定不设预算和费用告警（NFR4.3）。
