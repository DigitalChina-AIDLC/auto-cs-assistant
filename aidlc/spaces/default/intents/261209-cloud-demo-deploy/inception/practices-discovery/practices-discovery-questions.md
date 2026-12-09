# 团队做法访谈：问题

依据：`team-practices.md` 与 `evidence.md` 的草稿。草稿里标了 [待确认] 的几项，证据不足，需要你来定。

## Q1 分支与合并

当前工作在分支 `yanlu-dev`，仓库的基线分支是 `main`，`yanlu-dev` 比 `main` 多两个提交，还没有合并。这次云端部署的代码和基础设施文件放在哪条分支，做完后怎么合并回 `main`？

A. 继续放在 `yanlu-dev`，做完后把 `yanlu-dev` 整体合并回 `main`（合并时压成一个提交）
B. 继续放在 `yanlu-dev`，做完后用普通合并提交并入 `main`，保留全部提交记录
C. 另开一条新分支做云端部署，做完后合并回 `main`；`yanlu-dev` 之前的内容先单独并入 `main`
X. Other (please specify)

[Answer]:A

## Q2 先做一个最小的端到端切片吗

要不要先做一个最小的端到端切片？切片的意思是先搭一个最小版本，让它从头到尾跑通：在 AWS 上启动一个容器，只通过 `/healthz` 健康检查。它用来先证明各部分能连起来，然后再加 Bedrock 权限、公网访问和网页。

A. 要，先做这个最小切片，通过后再往上加
B. 不要，按设计一次做完整个部署
X. Other (please specify)

[Answer]:A

## Q3 云端基础设施代码要不要自动化检查

云上的基础设施代码（容器镜像、基础设施模板）要怎么检查？

A. 做静态检查：模板 lint、Dockerfile lint 和镜像构建检查，不设覆盖率下限
B. 只靠部署后的冒烟检查，不做静态检查
C. 静态检查加覆盖率下限（`org.md` 对 infra 范围建议 80%，团队没确认过）
X. Other (please specify)

[Answer]:B

## Q4 部署工具与版本标记

基础设施用什么工具来描述和部署，部署版本怎么标记？

A. AWS CDK（Python），由你在本机用命令部署，部署的版本用 git 标签标记，标签推送到远端
B. AWS CloudFormation 模板，由你在本机用命令部署，部署的版本用 git 标签标记，标签推送到远端
C. AWS CDK（Python），本机命令部署，沿用本地 git 标签，不推送
X. Other (please specify)

[Answer]:A

## Q5 环境与审批

云上要几个环境，部署后谁批准？

A. 只有一个演示环境，沿用负责人单人审批
B. 一个预发环境加一个演示环境，先发预发，通过后再发演示，负责人单人审批
X. Other (please specify)

[Answer]:A

## Q6 基础设施代码的风格

基础设施代码和 Dockerfile 的风格约定怎么定？目前仓库里没有这类文件，没有已有做法可依。

A. 沿用现有的 Python 约定（ruff、行宽 100、中文注释），基础设施代码放在仓库根目录的 `infra/` 目录，Dockerfile 放在 `backend/` 旁边的仓库根目录
B. 只沿用 Python 约定，目录与命名由设计阶段决定
X. Other (please specify)

[Answer]:A

## Consolidated Summary Confirmation

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
