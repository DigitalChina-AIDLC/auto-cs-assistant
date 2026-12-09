# 构建与交付流水线：U1 u1-domain-rules

依据：
- `inception/domain-design/components.md`（RuleEngine、AccessPolicy、PrivacyFilter、SafetyGuard、TriageService）
- `construction/u1-domain-rules/functional-design/functional-spec.md`（纯函数库，不访问网络）
- `construction/u1-domain-rules/nfr-requirements/security-requirements.md`
- `construction/u1-domain-rules/nfr-requirements/tech-stack-decisions.md`

本方案没有执行 NFR Design 阶段，所以安全设计和逻辑组件两份上游文档都不存在。这里直接以 NFR Requirements 的产出作为依据。

U1 是一个 Python 库。它不部署任何 AWS 资源，所以本单元不需要基础设施规格和监控设计，只需要构建、测试和发布流程。打包好的库会被 U2 和 U4 的部署产物一起带上。

## 流水线阶段

| 顺序 | 阶段 | 内容 | 通过条件 |
|---|---|---|---|
| 1 | 代码检查 | `ruff check` 加 `ruff format --check` | 无错误 |
| 2 | 类型检查 | `mypy --strict`，检查 `autocs_rules` 包 | 无错误 |
| 3 | 规则文件校验 | 用 BR1.1 的加载函数校验 `业务规则.json` 和 `redline_lexicon.json` | 加载成功，红线词典覆盖全部 7 个 RED 症状码（NFR1.1） |
| 4 | 单元测试 | `pytest`，包括红线口语测试集（NFR1.2、NFR1.3）、脱敏测试（NFR3.1、NFR3.2）、权限测试（NFR4.1 至 NFR4.3）、确定性测试（NFR2.1） | 全部通过；红线测试集召回率 100% |
| 5 | 打包 | 构建 wheel，版本号由包版本、规则版本和词典版本组成，例如 `0.1.0+CS-DEC-V1.RL-LEX-V1` | 构建成功 |
| 6 | 发布 | wheel 作为流水线产物，交给 U2 和 U4 的构建阶段使用 | 产物已上传 |

阶段 1 到阶段 4 不需要网络，也不需要 AWS 凭证（NFR8.1）。开发者在本地运行相同的命令，就能得到相同的结果。

## 运行位置

- 本地：开发者执行 `ruff`、`mypy`、`pytest`。
- 流水线：放在部署流水线阶段确定的流水线工具中运行，作为 U2 和 U4 构建之前的公共步骤，默认使用 AWS CodeBuild。U1 自身没有部署环境，没有环境晋级（dev 到 staging 到 prod）这一步。

## 发布与回滚

- 每次发布都绑定一个规则版本和一个红线词典版本。规则文件或词典变更必须经过单元测试。词典变更还需要附上售后与法务的签字记录（资料“开工与交付清单”）。
- 回滚方式：U2 和 U4 重新引用上一个 wheel 版本，再重新部署。U1 不保存状态，回滚不涉及数据迁移。

## 密钥管理

本单元不使用任何密钥或凭证，流水线也不向它注入任何密钥。

## Sources

- `inception/domain-design/components.md`、`construction/u1-domain-rules/functional-design/functional-spec.md`、`construction/u1-domain-rules/nfr-requirements/security-requirements.md`、`construction/u1-domain-rules/nfr-requirements/tech-stack-decisions.md`
