# NFR 需求：问题

依据：`inception/requirements-analysis/requirements.md`（已批准）。这个计划没有拆分单元，所以这一轮把云端演示当作一个整体来写。

需求分析里已经定下的目标这里不再问：不要求高可用（NFR2）、调用模型的回合 P95 不超过 8 秒但云上不作为通过条件（NFR3）、只开 443、消息上限 2000 字符（NFR1）、会话空闲 30 分钟失效（NFR6.1）、只运行一个实例（FR3.2）。

下面两件事需要你的实际情况，我不能替你定。

## Q1 演示时同时有多少人在用

这决定一个实例够不够用，以及模型调用有没有可能被限流。后端是单进程，会话存在内存里，所以只能纵向放大，不能加实例。

A. 最多 5 人同时在用（你自己加几个同事）
B. 最多 20 人同时在用（一次小型演示会）
C. 100 人左右，公开分享出去
X. Other (please specify)

[Answer]: A

## Q2 云端日志保留多久

云端日志服务里的应用日志（含回合记录）保留多少天？日志本身也是计费项。本机的回合记录文件保留 7 天。

A. 7 天，和本机一致
B. 30 天
C. 1 天（够排查当天的问题，省钱）
X. Other (please specify)

[Answer]: X. 保留 3 天

## Consolidated Summary Confirmation

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
