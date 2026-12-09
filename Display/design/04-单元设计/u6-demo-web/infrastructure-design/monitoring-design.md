# 监控设计：U6 u6-demo-web

依据：`construction/u6-demo-web/infrastructure-design/infrastructure-specification.md`、`construction/u6-demo-web/nfr-requirements/security-requirements.md`、`inception/requirements-analysis/requirements.md`（NFR6）。

演示页没有部署，所以没有指标、告警、日志组和仪表盘。

| 项目 | 做法 | 理由 |
|---|---|---|
| 页面自己的日志 | 不输出。页面不使用控制台输出和浏览器存储（NFR3.1） | 避免输入原话落到浏览器日志里 |
| 指标和告警 | 无 | 本地演示进程，没有运行时可监控 |
| 可观测内容 | 页面在“详情面板”里显示后端返回的脱敏 trace、result 和工单回执，使用者演示时可以直接看到每一步 | 这就是演示页的可观测性：它把 U4 的 trace 展示出来（FR11.3） |
| 排查方式 | 页面错误条显示状态码和后端 error 字段（BR4.1、BR4.2）；服务端的排查看 U4 的 trace 文件（`local_app --trace-file`），其监控设计见 U4 的 monitoring-design.md | 页面不重复实现服务端监控 |

## Sources

- `construction/u6-demo-web/infrastructure-design/infrastructure-specification.md`、`construction/u6-demo-web/nfr-requirements/security-requirements.md`
- `construction/u4-conversation/infrastructure-design/monitoring-design.md`
