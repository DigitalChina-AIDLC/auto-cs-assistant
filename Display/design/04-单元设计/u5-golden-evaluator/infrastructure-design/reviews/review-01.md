## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 派发说明未给出 Date for this review 行，此处不填写日期
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/infrastructure-design/cicd-pipeline.md > 流水线阶段 第 6、7 行；交付与版本 | 阶段 6、7 的命令用 `<黄金数据集 json>`，交付一节只说“从客户提供的位置读取，路径通过参数传入”。没有写流水线在 CI 里怎样拿到数据集：存放位置、谁有读取权限、怎样挂载到运行环境、数据集缺失时阶段怎么处理。同时这两个阶段写成“在 U4 的阶段 4 和阶段 9 里运行”，所以不清楚它们属于 U5 自己的流水线，还是只是 U4 流水线对评测器的调用。U4 流水线（阶段 4、9）同样没有说明数据集来源，两条流水线都跑不起来。 | 写明数据集在 CI 中的获取方式（例如客户侧受控存储，经 OIDC 角色只读拉取到运行器临时目录，运行结束即清理，且不上传到 S3 或制品库）。写明阶段 6、7 归属：U5 流水线只做阶段 1 至 5，阶段 6、7 由 U4 流水线调用，或者 U5 自己也运行并说明数据集来源。数据集缺失时按退出码 2 让阶段失败。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/infrastructure-design/cicd-pipeline.md > 阶段 6、7 通过条件 | 通过条件只写业务结果（红线全部通过、重跑一致），没有写评测器的退出码 0、1、2 在流水线里怎样处理。缺少这些约定：退出码非 0 阶段即失败；退出码 2（数据集或参数错误、live 缺凭证或模型配置、写后扫描发现未脱敏内容）与退出码 1（用例失败、不稳定、降级运行）要分别报告，且不能重试成离线模式；live 阶段降级运行（退出码 1）不得用重试掩盖；阶段失败后仍要上传已脱敏的 trace，便于排查。阶段 7 的通过条件也漏了全局断言（pii_leaks、cross_tenant_disclosures 为 0），阶段 6 有而阶段 7 没有。 | 在两个阶段的通过条件里写明：评测器退出码必须为 0；退出码 1 和 2 都使阶段失败并在日志里给出原因类别；失败时仍执行制品上传步骤（但见下一条对退出码 2 的限制）；阶段 7 补上全局断言为 0 和“不是降级运行”。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/infrastructure-design/cicd-pipeline.md > 交付与版本 | 黄金数据集不进代码仓库和包，这一约束没有任何自动检查。`eval-out/` 加入 `.gitignore` 只是“建议，由使用者决定是否采纳”，评测器默认输出目录就在工作目录下；评测器与 U1 至 U4 共用 `pyproject.toml`，也没有检查构建出的包或 U4 镜像里不含数据集文件和 `eval-out`。制品上传没有限定：上传的基线表含 judge_criteria 原句和已脱敏的答复，来自客户数据集，但上传、保留 30 天、访问范围都写得很松（“可以作为制品保存”），也没有说明评测器以退出码 2 结束（写后扫描发现未脱敏内容并删除文件）时不得上传该输出目录。 | 增加一个检查：构建 sdist 或 wheel 后断言包内没有数据集文件和 `eval-out`；检查仓库里没有被跟踪的数据集和 `eval-out`，并把 `eval-out/` 加入 `.gitignore` 作为必做项。制品上传改为明确规则：只在评测器退出码为 0 或 1 时上传 `baseline.md`、`baseline.json`、`traces/`；退出码 2 不上传；保留 30 天；访问限于项目成员。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/infrastructure-design/cicd-pipeline.md > 阶段 7 与 密钥管理 | live 模式用 OIDC 临时凭证符合要求，但没有写这个角色的范围：只允许 dev 环境，权限限于调用 Bedrock 模型和 Guardrails，不得用于 prod，不在来自分叉或未审核的拉取请求上运行。阶段 7 只写“Bedrock 和 Guardrail 配置”，U4 阶段 9 写的是“真实模型、Guardrail 和 Knowledge Base”，而 U5 的 NFR8.2 写的是只有模型和 Guardrails 访问 AWS，检索为进程内实现，两边对 live 模式的 AWS 访问范围不一致。 | 写明 live 评测角色的最小权限和只限 dev 的范围，以及触发条件。让 U4 阶段 9 和 U5 阶段 7 对 live 模式访问哪些 AWS 资源（是否含 Knowledge Base）的描述一致。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/infrastructure-design/cicd-pipeline.md > 阶段 6 与 U4 流水线阶段 4 | U5 阶段 6 用 `--repeat 3`，U4 阶段 4 的描述是“核心 20 例、检查确定性字段”，没有提 3 次重跑；U4 阶段 9 才写每例 3 次。阶段 7 通过条件里“红线可回 100%”应为“红线召回 100%”。 | 让两边对离线评测重跑次数的写法一致；更正阶段 7 的措辞。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/infrastructure-design/traceability.json > coverage 中 NFR3.3、NFR3.1、NFR6.1、NFR8.1、NFR8.3 | 取舍标准不统一。NFR3.3（pii_leaks、cross_tenant_disclosures 全局断言）标为 N/A，但阶段 6 的通过条件就以这两项为 0 作为判据，应映射为 OK（阶段 6、7）。NFR3.1、NFR6.1 标为 OK 并指向“交付一节”，那一节只涉及制品的存放，实际由评测器代码和阶段 3 单元测试实现，映射目标应补上阶段 3。NFR8.1 的 OK 指向阶段 3，合理。其余 N/A（NFR4.1、NFR5.1、NFR5.2、NFR7.1）是代码内行为，N/A 成立；全部 13 个上游编号都已覆盖，没有遗漏。 | 把 NFR3.3 改为 OK，目标写阶段 6、7 的全局断言通过条件；NFR3.1、NFR6.1 的目标补充阶段 3 的单元测试。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 未运行 | 本阶段只交付 cicd-pipeline.md 和 traceability.json，派发说明没有列出验证工具 | 结论来自对制品、U5 功能设计和 NFR、U4 流水线的交叉阅读；已核对 traceability.json 的 13 个上游编号与 security-requirements.md 一致 |

### Summary

阶段 1 至 5 适合不部署的库，不存在部署、回滚、基础设施问题；离线评测由 U4 阶段 4 调用、在线评测由 U4 阶段 9 调用，与 U4 流水线基本一致，凭证使用 OIDC 临时凭证也正确。主要缺口是数据集在 CI 中的来源和阶段归属没有交代、退出码和失败时的制品处理没有写、“数据集不进仓库和包”缺少自动检查，三条 Major 超过阈值，所以本次为 NOT-READY（咨询性意见，由人在审批时权衡）。
