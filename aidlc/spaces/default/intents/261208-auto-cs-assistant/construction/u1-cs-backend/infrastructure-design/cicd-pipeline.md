# 构建与检查流程：u1-cs-backend

依据：`construction/u1-cs-backend/nfr-requirements/tech-stack-decisions.md`（Ruff、pytest、模型桩）、`security-requirements.md`（NFR3.6、NFR6.1、NFR6.3）、本阶段问题文件 [Q1]（不搭 CI 服务，用本地检查脚本）、`construction/u1-cs-backend/functional-design/functional-spec.md`。

## 本地检查脚本

仓库根目录提供一个检查脚本（Windows 用 PowerShell 版本，其他系统用 shell 版本，两者步骤相同）。每次提交前在本机运行，任一步失败即停止并返回非零退出码。

| 顺序 | 步骤 | 内容 | 失败条件 |
|---|---|---|---|
| 1 | 格式与静态检查 | `ruff format --check` 与 `ruff check` | 任何格式差异或 lint 错误 |
| 2 | 密钥扫描 | 扫描代码与配置中的 AWS 访问密钥模式和凭证文件路径拼接（NFR6.1） | 发现任一匹配 |
| 3 | 单元测试 | pytest 运行规则引擎、拦截与脱敏、车况、工单、回复后置检查等单元测试；模型调用全部用桩，不需要 AWS 凭证 | 任一测试失败 |
| 4 | 接口测试 | pytest 用 FastAPI TestClient 以 `APP_MODE=test` 启动应用，覆盖回合接口、演示接口、测试控制接口、`/healthz`、默认模式下测试接口返回 404（NFR3.6） | 任一测试失败 |

检查脚本不运行评测脚本，也不调用 Bedrock。

## 需要 AWS 的手动步骤

| 步骤 | 何时运行 | 内容 |
|---|---|---|
| Bedrock 冒烟 | 课前一次；切换区域或模型后 | 冒烟脚本用配置的区域与模型发起一次最小 Converse 调用，失败时输出区域、模型标识和错误码（NFR6.3） |
| 黄金数据集评测 | 第二天基线与复测 | 以 `APP_MODE=test` 启动后端，运行 U3 的评测脚本 |

## 交付与回滚

- 交付方式：在本机从仓库启动进程（`APP_MODE=demo` 用于演示，`APP_MODE=test` 用于评测）。
- 回滚：回到上一个通过检查脚本的 git 提交，重启进程；进程内存储随重启清空，没有数据迁移。
- 规则配置回滚：规则文件带版本号，回到上一提交即恢复上一版本规则；trace 中的 rule_version 可以对照。

## 密钥与配置

- 不在仓库中保存任何 AWS 凭证；凭证由开发者本机的 AWS 配置或环境变量提供，交给 boto3 默认凭证链（NFR6.1）。
- 模式、区域、模型标识通过环境变量配置（NFR6.2），仓库提供不含任何敏感值的 `.env.example` 说明各变量。

## 以后接入 CI

第二天之后如需 CI，把上表的步骤 1 至 4 原样放进 GitHub Actions 或 CodeBuild 即可；这些步骤不需要 AWS 凭证。
