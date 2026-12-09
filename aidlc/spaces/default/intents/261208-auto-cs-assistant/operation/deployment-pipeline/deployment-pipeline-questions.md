# 部署流水线 - 澄清问题

依据：
- `construction/u2-business-tools/infrastructure-design/infrastructure-specification.md`、`cicd-pipeline.md`
- `construction/u4-conversation/infrastructure-design/infrastructure-specification.md`、`cicd-pipeline.md`
- `construction/u6-demo-web/infrastructure-design/infrastructure-specification.md`（演示页不部署）
- `construction/build-and-test/build-and-test-summary.md`
- 工作区已有部署产物：`deploy/u2-business-tools/Dockerfile`、`deploy/u4-conversation/Dockerfile`；还没有 CDK 代码

本方案不包含 CI Pipeline 阶段，所以没有 ci-config 和 quality-gates，本阶段把单元设计里的检查步骤直接放进交付流水线。区域 us-east-1，环境 dev 和 prod。

请在 `[Answer]:` 后填写选项字母；选 X 时请写明您的说法。

## Q1. 用什么流水线工具？

A. GitHub Actions：通过 OIDC 角色访问 AWS，prod 部署用 GitHub Environment 的必需审批人
B. AWS CodePipeline 加 CodeBuild：prod 前加手动审批动作
C. 只写本地脚本（Makefile 或 PowerShell），手动运行，不建流水线
X. Other (please specify)

[Answer]: B

> 修订说明：首次回答为 C（本地脚本）。审批时你要求“交付方式请考虑：可以在AWS上直接部署的，不是在我自己的电脑本地跑的”，因此改为 B：流水线运行在 AWS 上。

## Q2. AgentCore Runtime 怎么发布新版本？

A. 全量切换：新版本部署后先跑冒烟，通过后把命名端点指向新版本；失败就指回上一版本（两个单元的设计都是这样写的）
B. 金丝雀：两个端点并存，按比例分流，观察指标后再全量
X. Other (please specify)

[Answer]: A

## Q3. 生产环境上线前需要谁审批？

A. 技术负责人和业务负责人两人都审批，审批前先看 dev 的在线评测基线表（单元设计的写法）
B. 只需技术负责人一人审批
X. Other (please specify)

[Answer]: B

## Q4. 工具的分阶段开放（灰度）怎么做？

A. 按资料要求：prod 先只开放只读工具 `get_vehicle`、`get_vehicle_status`，观察后再通过 `AUTOCS_ENABLED_TOOLS` 开放 `open_case`；不另外引入功能开关服务
B. 用 AWS AppConfig 做功能开关，运行时切换，不需要重新部署
C. 一次全部开放
X. Other (please specify)

[Answer]: C

