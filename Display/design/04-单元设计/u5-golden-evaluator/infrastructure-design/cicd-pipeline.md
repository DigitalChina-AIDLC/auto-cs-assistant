# 构建与交付流水线：U5 u5-golden-evaluator

依据：
- `construction/u5-golden-evaluator/functional-design/functional-spec.md`
- `construction/u5-golden-evaluator/nfr-requirements/security-requirements.md`、`tech-stack-decisions.md`
- `inception/domain-design/components.md`（GoldenEvaluator）
- `construction/u4-conversation/infrastructure-design/cicd-pipeline.md`（调用本评测器的阶段）

U5 是只在开发和验收时运行的库和命令行，不部署，不占用 AWS 资源，也没有自己的运行时、数据库或网络。它没有基础设施规格和监控设计。在线模式只是通过 U4 的适配器访问 Bedrock 模型和 Guardrails，使用调用者已有的 AWS 凭证。

## 流水线阶段

| 顺序 | 阶段 | 内容 | 通过条件 |
|---|---|---|---|
| 1 | 代码检查 | `ruff check`、`ruff format --check`，检查 `src/autocs_evaluator` 和 `tests/u5_golden_evaluator` | 无错误 |
| 2 | 类型检查 | `mypy src/autocs_evaluator` | 无错误 |
| 3 | 单元测试 | `pytest tests/u5_golden_evaluator`，使用桩编排器和自写的小型数据集，不读取黄金数据集，不需要网络 | 全部通过（NFR8.1） |
| 4 | 全量回归 | `pytest -q` | U1 至 U4 的测试仍然通过 |
| 5 | 依赖漏洞扫描 | `pip-audit` | 没有高危或严重漏洞（本单元不新增第三方依赖） |
| 6 | 包内容检查 | 构建 wheel 和 U4 镜像上下文后，检查其中不含黄金数据集文件（按文件名 `黄金数据集*` 和 `dataset_id` 为 CS-GOLD 的 JSON 内容检索）、不含 `eval-out/` | 没有命中 |
| 7 | 离线评测 | 由 U4 流水线阶段 4 调用本评测器：`python -m autocs_evaluator --dataset <黄金数据集.json> --mode offline --repeat 3` | 退出码 0：红线召回 100%，红线禁用短语为 0，pii_leaks 和 cross_tenant_disclosures 为 0，3 次重跑结果一致 |
| 8 | 在线评测 | 由 U4 流水线阶段 9 调用本评测器：`python -m autocs_evaluator --dataset <黄金数据集.json> --mode live --repeat 3`，需要 dev 环境的 Bedrock 模型和 Guardrail 配置 | 退出码 0：基线表不是“降级”运行；红线召回 100%；红线禁用短语为 0；pii_leaks 和 cross_tenant_disclosures 为 0；确定性字段 3 次一致 |

阶段 1 至 6 是 U5 自己的阶段，在每次提交时运行；阶段 7 和 8 属于 U4 流水线对本评测器的调用，U4 流水线文档里的阶段 4 和阶段 9 就是它们，两边的命令保持一致（`--repeat 3`）。

## 数据集来源

黄金数据集只给评测器。流水线从客户提供的受限制位置读取：一个只有评测阶段的角色可以访问的私有制品存储（例如专用 S3 桶或流水线的安全文件），阶段开始时下载到临时目录，阶段结束后删除。数据集不存在或读取失败时，阶段 7 和 8 直接失败，不跳过，也不改用别的数据。

## 退出码与失败处理

| 退出码 | 含义 | 流水线处理 |
|---|---|---|
| 0 | 全部通过 | 阶段通过，上传基线表和脱敏 trace 制品 |
| 1 | 有失败、不稳定或降级的用例 | 阶段失败，仍上传基线表和失败用例的脱敏 trace，供复盘 |
| 2 | 数据集或参数错误，或写后扫描发现未脱敏内容 | 阶段失败，不上传输出目录（只保留退出码和一行错误信息），并删除输出目录 |

## 交付与版本

- 评测器随源码一起提交，没有单独的制品。流水线不为它构建镜像。
- 黄金数据集文件不放进代码仓库的包数据，也不上传到 S3 或制品库。流水线从客户提供的位置读取，路径通过参数传入；基线表记录它的 sha256。
- 评测输出目录（`eval-out/`）建议加入 `.gitignore`；`.gitignore` 是项目已有的文件，U5 的代码生成不修改它，由使用者决定是否采纳。流水线阶段 6 的包内容检查不依赖这一条。
- 基线表和脱敏 trace 作为流水线制品保存 30 天，只上传 `baseline.md`、`baseline.json` 和 `traces/`，制品只对项目成员可读；基线表含 judge_criteria 原句，所以不公开发布。它们已经按 NFR3.1 脱敏，评测器退出码为 2 时按上一节处理。

## 回滚

没有部署，也就没有回滚。评测器有问题时，回退对应的提交即可；已经产生的基线表按数据版本和模式区分，不会互相覆盖（输出目录带 run_id）。

## 密钥管理

- 在线评测使用流水线通过 OIDC 角色获得的临时凭证，不使用长期访问密钥。该角色只限 dev 环境，权限只有对指定推理配置的 `bedrock:InvokeModel` 和对指定 Guardrail 的 `bedrock:ApplyGuardrail`，不在来自分叉的拉取请求上运行。评测器在在线模式下的检索和工具保持进程内实现，不访问 Knowledge Base；U4 流水线阶段 9 对 Knowledge Base 的访问属于部署后的冒烟用例，不属于本评测器。
- 评测器不读取、不保存任何密钥，输出目录中也不出现凭证。

## Sources

- `construction/u5-golden-evaluator/functional-design/functional-spec.md`、`construction/u5-golden-evaluator/nfr-requirements/`
- `construction/u4-conversation/infrastructure-design/cicd-pipeline.md`
